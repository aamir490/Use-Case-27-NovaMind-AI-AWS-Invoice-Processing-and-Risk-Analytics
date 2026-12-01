"""Durable OCR coordination with mocked DynamoDB and Textract."""
import json
import sys
from datetime import datetime, timezone, timedelta
from pathlib import Path
from unittest.mock import Mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lambdas" / "ocr"))
from async_workflow import (CompletionNotBound, begin_async_ocr, record_completion,
                            completion_state, collect_owned_pages)
from expense_results import ExpenseResultError

BUCKET = "uploads"
TOPIC = "arn:aws:sns:us-east-1:123456789012:AmazonTextractTest"
ROLE = "arn:aws:iam::123456789012:role/TextractTest"


def event():
    invoice = "inv_20261129_abcdef12"
    return dict(tenant_id="tenant-a", invoice_id=invoice, job_id=f"job_{invoice}",
                s3_key=f"invoices/tenant-a/{invoice}.pdf", object_version="v1",
                execution_id="a" * 64, bucket=BUCKET)


def job(**overrides):
    return dict(event(), status="PROCESSING", stage="OCR",
                claimed_at=(datetime.now(timezone.utc)-timedelta(minutes=1)).isoformat(), **{}) | overrides


def table_for(*jobs):
    table = Mock()
    if len(jobs) == 1:
        table.get_item.return_value = {"Item": jobs[0]}
    else:
        table.get_item.side_effect = [{"Item": j} for j in jobs]
    return table


def notice(**changes):
    e = event()
    data = dict(JobId="provider1", JobTag=e["execution_id"], Status="SUCCEEDED",
                API="StartExpenseAnalysis", DocumentLocation={"S3Bucket": BUCKET, "S3ObjectName": e["s3_key"]})
    data.update(changes)
    return {"body": json.dumps({"Type": "Notification", "TopicArn": TOPIC, "Message": json.dumps(data)})}


def begin(table, client, e=None):
    return begin_async_ocr(table, client, event() if e is None else e, bucket=BUCKET, topic_arn=TOPIC, role_arn=ROLE)


def record(table, n=None):
    return record_completion(table, notice() if n is None else n, bucket=BUCKET, topic_arn=TOPIC)


def test_start_binds_exact_version_and_execution():
    table, client = table_for(job()), Mock()
    client.start_expense_analysis.return_value = {"JobId": "provider1"}
    assert begin(table, client) == "provider1"
    assert table.get_item.call_args.kwargs["ConsistentRead"] is True
    assert client.start_expense_analysis.call_args.kwargs["DocumentLocation"]["S3Object"]["Version"] == "v1"
    call = table.update_item.call_args.kwargs
    assert "object_version = :version" in call["ConditionExpression"]
    assert "execution_id = :execution" in call["ConditionExpression"]
    assert "#s = :active" in call["ConditionExpression"]
    assert call["ExpressionAttributeValues"][":provider"] == "provider1"


def test_replay_uses_persisted_provider_id():
    table, client = table_for(job(textract_job_id="provider1")), Mock()
    assert begin(table, client) == "provider1"
    client.start_expense_analysis.assert_not_called()
    table.update_item.assert_not_called()


@pytest.mark.parametrize("change", [dict(tenant_id="tenant-b"), dict(object_version="v2"), dict(execution_id="b"*64), dict(status="DELETING"), dict(stage="AI_ANALYSIS")])
def test_wrong_or_inactive_job_cannot_start(change):
    table, client = table_for(job(**change)), Mock()
    with pytest.raises(ExpenseResultError):
        begin(table, client)
    client.start_expense_analysis.assert_not_called()
    table.update_item.assert_not_called()


def test_stale_claim_refused():
    table, client = table_for(job(claimed_at=(datetime.now(timezone.utc)-timedelta(days=2)).isoformat())), Mock()
    with pytest.raises(ExpenseResultError, match="Stale"):
        begin(table, client)
    client.start_expense_analysis.assert_not_called()


def test_notification_records_bound_completion():
    table = table_for(job(textract_job_id="provider1"))
    assert record(table) is True
    call = table.update_item.call_args.kwargs
    assert "textract_job_id = :provider" in call["ConditionExpression"]
    assert "attribute_not_exists(textract_status)" in call["ConditionExpression"]
    assert call["ExpressionAttributeValues"][":result"] == "SUCCEEDED"


def test_early_notification_is_retriable():
    table = table_for(job())
    with pytest.raises(CompletionNotBound):
        record(table)
    table.update_item.assert_not_called()


@pytest.mark.parametrize("status", ["FAILED", "ERROR", "PARTIAL_SUCCESS"])
def test_failed_notification_never_becomes_success(status):
    table = table_for(job(textract_job_id="provider1"))
    assert record(table, notice(Status=status)) is True
    assert table.update_item.call_args.kwargs["ExpressionAttributeValues"][":result"] == "FAILED"


@pytest.mark.parametrize("change", [dict(JobId="other"), dict(JobTag="b"*64), dict(API="StartDocumentAnalysis"), dict(DocumentLocation={"S3Bucket":"other", "S3ObjectName":event()["s3_key"]})])
def test_wrong_completion_identity_never_writes(change):
    table = table_for(job(textract_job_id="provider1"))
    with pytest.raises(ExpenseResultError):
        record(table, notice(**change))
    table.update_item.assert_not_called()


def test_wrong_topic_rejected_before_read():
    table = Mock()
    n = notice(); env = json.loads(n["body"]); env["TopicArn"] = "other"; n["body"] = json.dumps(env)
    with pytest.raises(ExpenseResultError):
        record(table, n)
    table.get_item.assert_not_called()


@pytest.mark.parametrize("status", ["DELETING", "DELETED", "COMPLETED", "FAILED"])
def test_late_notifications_cannot_reopen_job(status):
    table = table_for(job(status=status, textract_job_id="provider1"))
    assert record(table) is False
    table.update_item.assert_not_called()


def test_duplicate_notification_is_noop():
    table = table_for(job(textract_job_id="provider1", textract_status="SUCCEEDED"))
    assert record(table) is False
    table.update_item.assert_not_called()


def test_conflicting_notification_fails_closed():
    table = table_for(job(textract_job_id="provider1", textract_status="FAILED"))
    with pytest.raises(ExpenseResultError, match="Conflicting"):
        record(table)
    table.update_item.assert_not_called()


@pytest.mark.parametrize("status,expected", [(None,"WAITING"),("SUCCEEDED","SUCCEEDED"),("FAILED","FAILED")])
def test_read_completion_state(status, expected):
    assert completion_state(table_for(job(textract_job_id="provider1", textract_status=status)), event(), bucket=BUCKET) == expected


def test_collect_only_successful_owned_job():
    table, client = table_for(job(textract_job_id="provider1")), Mock()
    with pytest.raises(ExpenseResultError):
        collect_owned_pages(table, client, event(), bucket=BUCKET)
    client.get_expense_analysis.assert_not_called()


def test_collect_bound_job_and_check_fence():
    j = job(textract_job_id="provider1", textract_status="SUCCEEDED")
    table, client = table_for(j), Mock()
    client.get_expense_analysis.return_value = {"JobStatus":"SUCCEEDED", "DocumentMetadata":{"Pages":1},
        "ExpenseDocuments":[{"ExpenseIndex":1,"SummaryFields":[{"Type":{"Text":"TOTAL"},"ValueDetection":{"Text":"100"},"PageNumber":1}]}]}
    result = collect_owned_pages(table, client, event(), bucket=BUCKET)
    assert result["page_count"] == 1
    assert client.get_expense_analysis.call_args.kwargs["JobId"] == "provider1"
    assert table.get_item.call_count == 3


def test_collect_fence_stops_after_ownership_changes():
    j = job(textract_job_id="provider1", textract_status="SUCCEEDED")
    table, client = table_for(j, dict(j, status="DELETING")), Mock()
    with pytest.raises(ExpenseResultError):
        collect_owned_pages(table, client, event(), bucket=BUCKET)
    client.get_expense_analysis.assert_not_called()
