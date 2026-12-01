"""Phase 06B.1: pure transport tests; all Textract calls are mocked."""
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lambdas" / "ocr"))
from expense_results import (ExpenseNotReady, ExpenseResultError,
                             collect_expense_results, start_expense_job)


def page(docs=None, token=None, status="SUCCEEDED", pages=2, **extra):
    result = {"JobStatus": status, "DocumentMetadata": {"Pages": pages},
              "ExpenseDocuments": docs if docs is not None else [{"ExpenseIndex": 1}]}
    if token is not None:
        result["NextToken"] = token
    return dict(result, **extra)


def client(*responses):
    mock = Mock()
    mock.get_expense_analysis.side_effect = responses
    return mock


def start_args():
    return dict(bucket="uploads", key="invoices/t/inv.pdf", version="version-1",
                execution_id="a" * 64, topic_arn="arn:aws:sns:us-east-1:123456789012:AmazonTextractTest",
                role_arn="arn:aws:iam::123456789012:role/TextractTest")


def test_start_preserves_version_and_stable_token():
    c = Mock()
    c.start_expense_analysis.return_value = {"JobId": "job_1"}
    assert start_expense_job(c, **start_args()) == "job_1"
    first = c.start_expense_analysis.call_args.kwargs
    start_expense_job(c, **start_args())
    assert first == c.start_expense_analysis.call_args.kwargs
    assert first["DocumentLocation"]["S3Object"]["Version"] == "version-1"
    assert len(first["ClientRequestToken"]) == 64
    assert first["JobTag"] == "a" * 64


def test_start_new_version_changes_token():
    c = Mock()
    c.start_expense_analysis.return_value = {"JobId": "job_1"}
    start_expense_job(c, **start_args())
    first = c.start_expense_analysis.call_args.kwargs["ClientRequestToken"]
    start_expense_job(c, **dict(start_args(), version="version-2"))
    assert c.start_expense_analysis.call_args.kwargs["ClientRequestToken"] != first


def test_start_refuses_unversioned_object():
    c = Mock()
    with pytest.raises(ValueError):
        start_expense_job(c, **dict(start_args(), version="null"))
    c.start_expense_analysis.assert_not_called()


def test_start_requires_job_id():
    c = Mock()
    c.start_expense_analysis.return_value = {}
    with pytest.raises(ExpenseResultError):
        start_expense_job(c, **start_args())


def test_collect_all_fragments_without_merging():
    a = {"ExpenseIndex": 1, "Blocks": [{"Page": 1}]}
    b = {"ExpenseIndex": 1, "Blocks": [{"Page": 2}]}
    d = {"ExpenseIndex": 2, "SummaryFields": [{"PageNumber": 2}]}
    c = client(page([a], token="next"), page([b, d]))
    result = collect_expense_results(c, "job_1")
    assert result["ExpenseDocuments"] == [a, b, d]
    assert result["DocumentMetadata"]["Pages"] == 2
    assert c.get_expense_analysis.call_args_list[0].kwargs == {"JobId": "job_1", "MaxResults": 20}
    assert c.get_expense_analysis.call_args_list[1].kwargs["NextToken"] == "next"


@pytest.mark.parametrize("status", ["FAILED", "PARTIAL_SUCCESS", "UNKNOWN"])
def test_collect_refuses_incomplete_status(status):
    with pytest.raises(ExpenseResultError):
        collect_expense_results(client(page(status=status)), "job_1")


def test_not_ready_does_not_poll():
    c = client(page(status="IN_PROGRESS"))
    with pytest.raises(ExpenseNotReady):
        collect_expense_results(c, "job_1")
    assert c.get_expense_analysis.call_count == 1


def test_collect_refuses_warnings():
    with pytest.raises(ExpenseResultError):
        collect_expense_results(client(page(Warnings=[{"ErrorCode": "warning"}])), "job_1")


def test_collect_refuses_repeated_token():
    c = client(page(token="same"), page(token="same"))
    with pytest.raises(ExpenseResultError, match="pagination"):
        collect_expense_results(c, "job_1")


def test_collect_enforces_request_limit():
    c = client(page(token="next"))
    with pytest.raises(ExpenseResultError, match="request limit"):
        collect_expense_results(c, "job_1", max_requests=1)


def test_collect_enforces_page_limit():
    with pytest.raises(ExpenseResultError, match="page limit"):
        collect_expense_results(client(page(pages=21)), "job_1")


def test_collect_enforces_byte_limit():
    with pytest.raises(ExpenseResultError, match="size limit"):
        collect_expense_results(client(page()), "job_1", max_bytes=1)


def test_collect_refuses_conflicting_page_counts():
    with pytest.raises(ExpenseResultError, match="Inconsistent"):
        collect_expense_results(client(page(token="next"), page(pages=3)), "job_1")


def test_collect_refuses_empty_results():
    with pytest.raises(ExpenseResultError, match="Missing"):
        collect_expense_results(client(page([])), "job_1")


def test_collect_checks_time_budget_before_each_request():
    c = client(page(token="next"))
    budget = Mock(side_effect=[None, TimeoutError("budget")])
    with pytest.raises(TimeoutError):
        collect_expense_results(c, "job_1", before_request=budget)
    assert c.get_expense_analysis.call_count == 1
