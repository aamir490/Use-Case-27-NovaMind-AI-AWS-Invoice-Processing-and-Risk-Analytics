"""Phase 05D lifecycle tests using mocked AWS clients."""
import importlib.util
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from botocore.exceptions import ClientError

LAMBDAS = Path(__file__).resolve().parents[2] / "lambdas"
sys.path.insert(0, str(LAMBDAS))
sys.path.insert(0, str(LAMBDAS / "api"))

from shared import db
import invoices

spec = importlib.util.spec_from_file_location(
    "job_reconcile_test", LAMBDAS / "sqs_trigger" / "reconcile.py")
reconcile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reconcile)

NOW = datetime(2026, 11, 28, 12, tzinfo=timezone.utc)


def job(status="PROCESSING", stage="STARTING", minutes=40):
    item = {"job_id": "job-1", "invoice_id": "inv-1", "tenant_id": "tenant-a",
            "status": status, "stage": stage,
            "updated_at": (NOW - timedelta(minutes=minutes)).isoformat()}
    if status == "PROCESSING":
        item["execution_id"] = "exec-1"
    return item


def aws_error(code):
    return ClientError({"Error": {"Code": code, "Message": "internal detail"}}, "DescribeExecution")


@pytest.fixture
def recovery(monkeypatch):
    calls = []
    monkeypatch.setattr(reconcile, "STATE_MACHINE_ARN",
                        "arn:aws:states:us-east-1:123456789012:stateMachine:invoice")
    monkeypatch.setattr(reconcile, "get_job", lambda *_: None)
    monkeypatch.setattr(reconcile, "fail_stale_job",
                        lambda item, stage: calls.append(stage) or True)
    return calls


@pytest.mark.parametrize("status,stage", [
    ("FAILED", "WORKFLOW_FAILED"), ("TIMED_OUT", "WORKFLOW_TIMED_OUT"),
    ("ABORTED", "WORKFLOW_ABORTED"), ("SUCCEEDED", "RESULT_MISSING"),
])
def test_terminal_workflow_reconciled(monkeypatch, recovery, status, stage):
    item = job()
    monkeypatch.setattr(reconcile, "get_job", lambda *_: item)
    def describe(**kwargs):
        assert kwargs["executionArn"] == "arn:aws:states:us-east-1:123456789012:execution:invoice:exec-1"
        return {"status": status}
    monkeypatch.setattr(reconcile.sfn, "describe_execution", describe)
    assert reconcile.reconcile_job(item, NOW)
    assert recovery == [stage]


@pytest.mark.parametrize("status", ["RUNNING", "PENDING_REDRIVE"])
def test_nonterminal_workflow_preserved(monkeypatch, recovery, status):
    item = job()
    monkeypatch.setattr(reconcile, "get_job", lambda *_: item)
    monkeypatch.setattr(reconcile.sfn, "describe_execution", lambda **_: {"status": status})
    assert not reconcile.reconcile_job(item, NOW)
    assert not recovery


@pytest.mark.parametrize("minutes,expected", [(10, False), (31, True)])
def test_missing_start_requires_grace_period(monkeypatch, recovery, minutes, expected):
    item = job(minutes=minutes)
    monkeypatch.setattr(reconcile, "get_job", lambda *_: item)
    def describe(**_):
        raise aws_error("ExecutionDoesNotExist")
    monkeypatch.setattr(reconcile.sfn, "describe_execution", describe)
    assert reconcile.reconcile_job(item, NOW) is expected
    assert recovery == (["START_EXPIRED"] if expected else [])


def test_transient_describe_error_not_terminal(monkeypatch, recovery):
    item = job()
    monkeypatch.setattr(reconcile, "get_job", lambda *_: item)
    def describe(**_):
        raise aws_error("ThrottlingException")
    monkeypatch.setattr(reconcile.sfn, "describe_execution", describe)
    with pytest.raises(ClientError):
        reconcile.reconcile_job(item, NOW)
    assert not recovery


def test_expired_pending_upload(monkeypatch, recovery):
    item = job("PENDING", "PENDING")
    monkeypatch.setattr(reconcile, "get_job", lambda *_: item)
    monkeypatch.setattr(reconcile.sfn, "describe_execution",
                        lambda **_: pytest.fail("pending job has no execution"))
    assert reconcile.reconcile_job(item, NOW)
    assert recovery == ["UPLOAD_EXPIRED"]


def test_stale_index_cannot_fail_completed_job(monkeypatch, recovery):
    monkeypatch.setattr(reconcile, "get_job", lambda *_: {"status": "COMPLETED"})
    assert not reconcile.reconcile_job(job(), NOW)
    assert not recovery


def test_failure_cas_checks_snapshot_and_owner(monkeypatch):
    calls = []
    class Table:
        def update_item(self, **kwargs):
            calls.append(kwargs)
            if len(calls) > 1:
                raise aws_error("ConditionalCheckFailedException")
    monkeypatch.setattr(db, "jobs_table", Table())
    assert db.fail_stale_job(job(), "WORKFLOW_TIMED_OUT")
    assert not db.fail_stale_job(job(), "WORKFLOW_TIMED_OUT")
    condition = calls[0]["ConditionExpression"]
    assert all(x in condition for x in ["tenant_id = :tenant", "invoice_id = :invoice",
                                         "#s = :old", "updated_at = :updated",
                                         "execution_id = :execution"])
    assert "REMOVE workflow_input" in calls[0]["UpdateExpression"]


def test_processing_transition_rejects_terminal_mutation():
    with pytest.raises(ValueError):
        db.update_job_status("job", "tenant", "FAILED", "OCR", execution_id="exec")
    with pytest.raises(ValueError):
        db.update_job_status("job", "tenant", "PROCESSING", "OCR", execution_id="")


def test_status_does_not_expose_provider_message(monkeypatch):
    import json
    monkeypatch.setattr(invoices, "get_invoice", lambda *_: None)
    monkeypatch.setattr(invoices, "get_job", lambda *_: {
        "status": "FAILED", "stage": "WORKFLOW_TIMED_OUT", "error_message": "private provider details"})
    response = invoices._get_status("tenant-a", "inv-1", {})
    assert "private provider details" not in response["body"]
    assert json.loads(response["body"])["error_message"] == db.FAILURE_MESSAGES["WORKFLOW_TIMED_OUT"]


def test_reconciler_queries_both_statuses_and_paginates(monkeypatch):
    calls = []
    class Table:
        def query(self, **kwargs):
            calls.append(dict(kwargs))
            if len(calls) == 1:
                return {"Items": [], "LastEvaluatedKey": {"job_id": "key"}}
            return {"Items": []}
    monkeypatch.setattr(reconcile, "jobs_table", Table())
    assert reconcile.handler({}, None) == {"inspected": 0, "marked_failed": 0, "deleted": 0}
    assert len(calls) == 4
    assert calls[1]["ExclusiveStartKey"] == {"job_id": "key"}
    assert "ExclusiveStartKey" not in calls[2]


@pytest.fixture
def ai_handler(monkeypatch):
    # Use the real prompt boundary; provider behavior remains mocked.
    monkeypatch.syspath_prepend(str(LAMBDAS / "ai_analysis"))
    spec = importlib.util.spec_from_file_location(
        "lifecycle_ai_handler", LAMBDAS / "ai_analysis" / "handler.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "update_job_status", lambda *a, **kw: True)
    return module


@pytest.mark.parametrize("raw", ["not json", "[]", '{"summary":"missing anomalies"}'])
def test_unusable_ai_output_fails(ai_handler, raw):
    with pytest.raises(ai_handler.AIAnalysisError):
        ai_handler._parse_json_response(raw)


def test_ai_service_error_cannot_become_success(monkeypatch, ai_handler):
    def invoke(_):
        raise ai_handler.AIAnalysisError("internal provider detail")
    monkeypatch.setattr(ai_handler, "_invoke_once", invoke)
    with pytest.raises(ai_handler.AIAnalysisError, match="^AI analysis failed$"):
        ai_handler.handler({"invoice_id": "inv", "tenant_id": "tenant",
                            "job_id": "job", "execution_id": "exec"}, None)
