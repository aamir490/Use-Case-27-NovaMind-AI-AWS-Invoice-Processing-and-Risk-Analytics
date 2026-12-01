"""Phase 05C regression tests (no AWS calls)."""
import json
from datetime import datetime, timezone
import pytest
from botocore.exceptions import ClientError
import importlib.util
import sys
from pathlib import Path

_LAMBDAS = Path(__file__).resolve().parents[2] / "lambdas"
sys.path.insert(0, str(_LAMBDAS))

_TRIGGER_PATH = _LAMBDAS / "sqs_trigger" / "handler.py"
_spec = importlib.util.spec_from_file_location(
    "idempotency_sqs_trigger", _TRIGGER_PATH
)
trigger = importlib.util.module_from_spec(_spec)
assert _spec.loader
_spec.loader.exec_module(trigger)


def _matching_job(extension="png"):
    return {
        "job_id": "job_inv_20261128_deadbeef",
        "invoice_id": "inv_20261128_deadbeef",
        "tenant_id": "tenant-a",
        "s3_key": (
            f"invoices/tenant-a/inv_20261128_deadbeef.{extension}"
        ),
        "status": "PENDING",
        "started_at": datetime.now(timezone.utc).isoformat(),
    }


def _s3_record(
    key="invoices/tenant-a/inv_20261128_deadbeef.png",
    bucket="uploads",
):
    return {
        "body": json.dumps({
            "Records": [{
                "s3": {
                    "bucket": {"name": bucket},
                    "object": {
                        "key": key,
                        "versionId": "version-1",
                    },
                }
            }]
        })
    }


from shared import db


def _claimed(monkeypatch):
    job = _matching_job()
    monkeypatch.setattr(trigger, "UPLOADS_BUCKET", "uploads")
    monkeypatch.setattr(trigger, "STATE_MACHINE_ARN", "arn:test")
    monkeypatch.setattr(trigger, "get_job", lambda *args: job)
    inspected = []
    monkeypatch.setattr(trigger, "_validate_uploaded_object", lambda *args: inspected.append(args))
    claims = []
    def claim(job_id, tenant, invoice, key, version, execution_id, workflow_input):
        claims.append(execution_id)
        job.update(status="PROCESSING", stage="STARTING", object_version=version,
                   execution_id=execution_id, workflow_input=workflow_input,
                   claimed_at=datetime.now(timezone.utc).isoformat())
        return True
    monkeypatch.setattr(trigger, "claim_processing_job", claim)
    return job, inspected, claims


def test_replay_uses_same_start_name_and_exact_input(monkeypatch):
    job, inspected, claims = _claimed(monkeypatch)
    starts = []
    monkeypatch.setattr(trigger.sfn, "start_execution", lambda **kw: starts.append(kw))
    trigger._process_record(_s3_record())
    trigger._process_record(_s3_record())
    assert len(claims) == 1 and len(inspected) == 1
    assert inspected[0][-1] == "version-1"
    assert starts[0] == starts[1]
    assert json.loads(starts[0]["input"])["object_version"] == "version-1"


def test_ambiguous_start_retries_without_new_execution_name(monkeypatch):
    _, _, claims = _claimed(monkeypatch)
    calls = []
    def start(**kw):
        calls.append(kw)
        if len(calls) == 1:
            raise TimeoutError("response lost")
        raise ClientError({"Error": {"Code": "ExecutionAlreadyExists", "Message": "exists"}}, "StartExecution")
    monkeypatch.setattr(trigger.sfn, "start_execution", start)
    with pytest.raises(TimeoutError):
        trigger._process_record(_s3_record())
    trigger._process_record(_s3_record())
    assert len(claims) == 1 and calls[0] == calls[1]


def test_other_version_and_terminal_job_do_not_start(monkeypatch):
    job, _, _ = _claimed(monkeypatch)
    calls = []
    monkeypatch.setattr(trigger.sfn, "start_execution", lambda **kw: calls.append(kw))
    trigger._process_record(_s3_record())
    record = _s3_record()
    record["body"] = record["body"].replace("version-1", "version-2")
    trigger._process_record(record)
    job["status"] = "COMPLETED"
    trigger._process_record(_s3_record())
    assert len(calls) == 1


def test_sqs_reports_only_failed_message(monkeypatch):
    seen = []
    def process(record):
        seen.append(record["messageId"])
        if record["messageId"] == "bad":
            raise TimeoutError()
    monkeypatch.setattr(trigger, "_process_record", process)
    assert trigger.handler({"Records": [{"messageId": "bad"}, {"messageId": "good"}]}, None) == {"batchItemFailures": [{"itemIdentifier": "bad"}]}
    assert seen == ["bad", "good"]


def test_atomic_claim_condition(monkeypatch):
    calls = []
    class Table:
        def update_item(self, **kw):
            calls.append(kw)
            if len(calls) > 1:
                raise ClientError({"Error": {"Code": "ConditionalCheckFailedException", "Message": "claimed"}}, "UpdateItem")
    monkeypatch.setattr(db, "jobs_table", Table())
    args = ("job", "tenant", "invoice", "key", "version", "execution", "{}")
    assert db.claim_processing_job(*args) is True
    assert db.claim_processing_job(*args) is False
    condition = calls[0]["ConditionExpression"]
    assert "attribute_not_exists(execution_id)" in condition and "tenant_id = :tenant" in condition and "#s = :pending" in condition


def test_completion_uses_transaction(monkeypatch):
    calls = []
    class Client:
        def transact_write_items(self, **kw): calls.append(kw)
    monkeypatch.setattr(db.boto3, "client", lambda *args: Client())
    item = {"invoice_id": "invoice", "tenant_id": "tenant", "execution_id": "execution", "job_id": "job"}
    assert db.complete_processing_job(item, "job", "execution") is True
    put, update = calls[0]["TransactItems"]
    assert put["Put"]["ConditionExpression"] == "attribute_not_exists(invoice_id)"
    assert "execution_id = :execution" in update["Update"]["ConditionExpression"]
    assert update["Update"]["ExpressionAttributeValues"][":tenant"] == {"S": "tenant"}


def test_terminal_transaction_replay(monkeypatch):
    class Client:
        def transact_write_items(self, **kw):
            raise ClientError({"Error": {"Code": "TransactionCanceledException", "Message": "already done"}}, "TransactWriteItems")
    monkeypatch.setattr(db.boto3, "client", lambda *args: Client())
    item = {"invoice_id": "invoice", "tenant_id": "tenant", "execution_id": "execution", "job_id": "job"}
    monkeypatch.setattr(db, "get_invoice", lambda *args: item)
    monkeypatch.setattr(db, "get_job", lambda *args: {"execution_id": "execution", "status": "COMPLETED"})
    assert db.complete_processing_job(item, "job", "execution") is False
    monkeypatch.setattr(db, "get_job", lambda *args: {"execution_id": "different", "status": "COMPLETED"})
    with pytest.raises(ClientError): db.complete_processing_job(item, "job", "execution")
