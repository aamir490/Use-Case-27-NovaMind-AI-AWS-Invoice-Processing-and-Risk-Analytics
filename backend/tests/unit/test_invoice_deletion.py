"""Phase 05E deletion tests; AWS operations are mocked."""
import importlib.util
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

LAMBDAS = Path(__file__).resolve().parents[2] / "lambdas"
sys.path.insert(0, str(LAMBDAS))
sys.path.insert(0, str(LAMBDAS / "api"))
from shared import db
import invoices


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, LAMBDAS / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


reconcile = load("deletion_reconcile_test", "sqs_trigger/reconcile.py")
trigger = load("deletion_trigger_test", "sqs_trigger/handler.py")
NOW = datetime(2026, 11, 29, tzinfo=timezone.utc)
TENANT = "tenant-a"
INVOICE = "inv_20261128_deadbeef"
KEY = f"invoices/{TENANT}/{INVOICE}.png"
PROCESSED = f"processed-text/{TENANT}/{INVOICE}.txt"


def job(status="COMPLETED", minutes=40):
    return {"tenant_id": TENANT, "invoice_id": INVOICE, "job_id": f"job_{INVOICE}",
            "s3_key": KEY, "execution_id": "exec-1", "status": status,
            "updated_at": (NOW - timedelta(minutes=minutes)).isoformat()}


def item():
    return {**job(), "processed_text_s3_key": PROCESSED}


def aws_error(code):
    return ClientError({"Error": {"Code": code, "Message": "private detail"}}, "Test")


def test_request_atomically_fences_and_deletes(monkeypatch):
    client = Mock()
    monkeypatch.setattr(db.boto3, "client", lambda *_: client)
    db.request_invoice_deletion(job(), item())
    update, delete = client.transact_write_items.call_args.kwargs["TransactItems"]
    assert update["Update"]["ExpressionAttributeValues"][":deleting"] == {"S": "DELETING"}
    assert "updated_at = :oldtime" in update["Update"]["ConditionExpression"]
    assert "REMOVE #ttl" in update["Update"]["UpdateExpression"]
    assert delete["Delete"]["Key"] == {"tenant_id": {"S": TENANT}, "invoice_id": {"S": INVOICE}}
    assert "execution_id = :execution" in delete["Delete"]["ConditionExpression"]


@pytest.mark.parametrize("bad_key", ["invoices/tenant-b/inv_20261128_deadbeef.png", KEY + ".bak"])
def test_invalid_key_never_transacts(monkeypatch, bad_key):
    client = Mock()
    monkeypatch.setattr(db.boto3, "client", lambda *_: client)
    with pytest.raises(ValueError):
        db.request_invoice_deletion({**job(), "s3_key": bad_key}, item())
    client.transact_write_items.assert_not_called()


def test_mismatched_invoice_execution_rejected(monkeypatch):
    client = Mock()
    monkeypatch.setattr(db.boto3, "client", lambda *_: client)
    with pytest.raises(ValueError):
        db.request_invoice_deletion(job(), {**item(), "execution_id": "other"})
    client.transact_write_items.assert_not_called()


def test_failed_job_can_be_deleted_without_invoice(monkeypatch):
    client = Mock()
    monkeypatch.setattr(db.boto3, "client", lambda *_: client)
    db.request_invoice_deletion(job("FAILED"), None)
    delete = client.transact_write_items.call_args.kwargs["TransactItems"][1]["Delete"]
    assert delete["ConditionExpression"] == "attribute_not_exists(invoice_id)"


@pytest.mark.parametrize("status,code", [("PENDING",409), ("PROCESSING",409),
                                         ("DELETING",202), ("DELETED",200)])
def test_duplicate_or_active_delete_does_not_mutate(monkeypatch, status, code):
    monkeypatch.setattr(invoices, "get_job", lambda *_: job(status))
    request = Mock()
    monkeypatch.setattr(invoices, "request_invoice_deletion", request)
    monkeypatch.setattr(invoices, "get_invoice", lambda *_: pytest.fail("no invoice read"))
    result = invoices._delete_invoice(TENANT, INVOICE, {})
    assert result["statusCode"] == code
    request.assert_not_called()


def test_accepted_request_not_reported_deleted(monkeypatch):
    monkeypatch.setattr(invoices, "get_job", lambda *_: job())
    monkeypatch.setattr(invoices, "get_invoice", lambda *_: item())
    request = Mock()
    monkeypatch.setattr(invoices, "request_invoice_deletion", request)
    result = invoices._delete_invoice(TENANT, INVOICE, {})
    assert result["statusCode"] == 202
    assert json.loads(result["body"])["deleted"] is False
    request.assert_called_once()


def test_transaction_conflict_returns_existing_deletion(monkeypatch):
    reads = iter([job(), job("DELETING")])
    monkeypatch.setattr(invoices, "get_job", lambda *_: next(reads))
    monkeypatch.setattr(invoices, "get_invoice", lambda *_: item())
    monkeypatch.setattr(invoices, "request_invoice_deletion",
                        Mock(side_effect=aws_error("TransactionCanceledException")))
    assert invoices._delete_invoice(TENANT, INVOICE, {})["statusCode"] == 202


@pytest.mark.parametrize("status", ["DELETING", "DELETED"])
def test_deleted_job_hidden_from_processing_status(monkeypatch, status):
    monkeypatch.setattr(invoices, "get_job", lambda *_: job(status))
    monkeypatch.setattr(invoices, "get_invoice", lambda *_: None)
    assert invoices._get_status(TENANT, INVOICE, {})["statusCode"] == 404


def test_version_cleanup_paginates_and_ignores_neighbor(monkeypatch):
    client = Mock()
    paginator = client.get_paginator.return_value
    paginator.paginate.side_effect = [
        iter([{"Versions": [{"Key": KEY, "VersionId": "v1"},
                             {"Key": KEY+".bak", "VersionId": "neighbor"}]},
              {"DeleteMarkers": [{"Key": KEY, "VersionId": "m1"}]}]),
        iter([{"Versions": [{"Key": KEY+".bak", "VersionId": "neighbor"}]}]),
    ]
    client.delete_objects.return_value = {}
    monkeypatch.setattr(reconcile, "s3", client)
    reconcile.purge_exact_key("uploads", KEY)
    assert client.delete_objects.call_args.kwargs["Delete"]["Objects"] == [
        {"Key": KEY, "VersionId": "v1"}, {"Key": KEY, "VersionId": "m1"}]
    assert paginator.paginate.call_count == 2


def test_partial_s3_failure_raises(monkeypatch):
    client = Mock()
    client.get_paginator.return_value.paginate.return_value = [
        {"Versions": [{"Key": KEY, "VersionId": "v1"}]}]
    client.delete_objects.return_value = {"Errors": [{"Code": "AccessDenied"}]}
    monkeypatch.setattr(reconcile, "s3", client)
    with pytest.raises(RuntimeError, match="incomplete"):
        reconcile.purge_exact_key("uploads", KEY)


def test_cleanup_grace_and_stale_index(monkeypatch):
    purge = Mock()
    monkeypatch.setattr(reconcile, "purge_exact_key", purge)
    for snapshot in [job("DELETING", 10), job("DELETED")]:
        monkeypatch.setattr(reconcile, "get_job", lambda *_: snapshot)
        assert not reconcile.reconcile_deletion(job("DELETING"), NOW)
    purge.assert_not_called()


def test_both_keys_cleaned_before_finish(monkeypatch):
    candidate = job("DELETING")
    monkeypatch.setattr(reconcile, "get_job", lambda *_: candidate)
    monkeypatch.setattr(reconcile, "UPLOADS_BUCKET", "uploads")
    monkeypatch.setattr(reconcile, "PROCESSED_BUCKET", "processed")
    calls = []
    monkeypatch.setattr(reconcile, "purge_exact_key", lambda bucket,key,ctx: calls.append((bucket,key)))
    monkeypatch.setattr(reconcile, "_exact_versions", lambda *args: iter(()))
    monkeypatch.setattr(reconcile, "finish_invoice_deletion", lambda *_: calls.append("done") or True)
    assert reconcile.reconcile_deletion(candidate, NOW)
    assert calls == [("uploads",KEY), ("processed",PROCESSED), "done"]


def test_failed_cleanup_cannot_finish(monkeypatch):
    candidate = job("DELETING")
    monkeypatch.setattr(reconcile, "get_job", lambda *_: candidate)
    monkeypatch.setattr(reconcile, "purge_exact_key", Mock(side_effect=RuntimeError("failed")))
    finish = Mock()
    monkeypatch.setattr(reconcile, "finish_invoice_deletion", finish)
    with pytest.raises(RuntimeError):
        reconcile.reconcile_deletion(candidate, NOW)
    finish.assert_not_called()


def test_finish_sets_ttl_and_conditional_tombstone(monkeypatch):
    table = Mock()
    monkeypatch.setattr(db, "jobs_table", table)
    assert db.finish_invoice_deletion(job("DELETING"))
    args = table.update_item.call_args.kwargs
    assert args["ExpressionAttributeValues"][":ttl"] >= int(datetime.now(timezone.utc).timestamp()) + 30*86400 - 5
    assert args["ExpressionAttributeValues"][":deleted"] == "DELETED"
    assert "updated_at = :oldtime" in args["ConditionExpression"]
    assert "REMOVE workflow_input" in args["UpdateExpression"]


@pytest.mark.parametrize("status", ["DELETING", "DELETED"])
def test_late_version_deleted_not_processed(monkeypatch, status):
    monkeypatch.setattr(trigger, "UPLOADS_BUCKET", "uploads")
    monkeypatch.setattr(trigger, "get_job", lambda *_: job(status))
    client = Mock()
    stepfunctions = Mock()
    monkeypatch.setattr(trigger, "s3", client)
    monkeypatch.setattr(trigger, "sfn", stepfunctions)
    trigger._process_s3_record({"s3": {"bucket": {"name": "uploads"},
                                      "object": {"key": KEY, "versionId": "late"}}})
    client.delete_object.assert_called_once_with(Bucket="uploads", Key=KEY, VersionId="late")
    stepfunctions.start_execution.assert_not_called()


def test_reappearing_object_blocks_finalization(monkeypatch):
    candidate = job("DELETING")
    monkeypatch.setattr(reconcile, "get_job", lambda *_: candidate)
    monkeypatch.setattr(reconcile, "purge_exact_key", Mock())
    monkeypatch.setattr(reconcile, "_exact_versions", lambda *_: iter([{"Key": KEY, "VersionId": "late"}]))
    finish = Mock()
    monkeypatch.setattr(reconcile, "finish_invoice_deletion", finish)
    with pytest.raises(RuntimeError, match="reappeared"):
        reconcile.reconcile_deletion(candidate, NOW)
    finish.assert_not_called()
