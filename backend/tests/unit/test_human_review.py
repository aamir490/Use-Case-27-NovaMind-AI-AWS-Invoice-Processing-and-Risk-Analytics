"""Human review API and conditional-write regression tests (no AWS calls)."""
import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError

LAMBDAS = Path(__file__).resolve().parents[2] / "lambdas"
sys.path.insert(0, str(LAMBDAS))
sys.path.insert(0, str(LAMBDAS / "api"))
from shared import db
import invoices

TENANT = "tenant-a"
ID = "inv_20261129_deadbeef"
STAMP = "2026-11-29T01:00:00Z"


def item(**updates):
    return {"tenant_id": TENANT, "invoice_id": ID, "status": "COMPLETED",
            "execution_id": "exec-1", "processed_at": STAMP,
            "quality_assessment": {"schema_version": 1, "status": "REVIEW_REQUIRED"}, **updates}


def event(body=None, method="POST", authenticated=True):
    return {"httpMethod": method, "path": f"/invoices/{ID}/review", "pathParameters": {"id": ID},
            "requestContext": {"authorizer": {"claims": {"sub": TENANT}}} if authenticated else {},
            "body": json.dumps({"decision": "VERIFIED", "processed_at": STAMP} if body is None else body)}


@pytest.fixture
def mocks(monkeypatch):
    read = Mock(return_value=item())
    write = Mock(return_value={"decision": "VERIFIED", "reviewer_sub": TENANT, "reviewed_at": STAMP})
    monkeypatch.setattr(invoices, "get_invoice", read)
    monkeypatch.setattr(invoices, "record_invoice_review", write)
    return read, write


@pytest.mark.parametrize("decision", ["VERIFIED", "REJECTED"])
def test_authenticated_review(mocks, decision):
    read, write = mocks
    response = invoices.handler(event({"decision": decision, "processed_at": STAMP}), None)
    assert response["statusCode"] == 201
    read.assert_called_once_with(TENANT, ID)
    write.assert_called_once_with(TENANT, ID, "exec-1", STAMP, decision)


def test_no_identity(mocks):
    assert invoices.handler(event(authenticated=False), None)["statusCode"] == 401
    mocks[0].assert_not_called(); mocks[1].assert_not_called()


@pytest.mark.parametrize("body", [[], {}, {"decision": "APPROVED", "processed_at": STAMP},
    {"decision": "VERIFIED", "processed_at": STAMP, "tenant_id": "victim"},
    {"decision": "VERIFIED", "processed_at": STAMP, "reviewer_sub": "victim"},
    {"decision": "VERIFIED", "processed_at": 1}, {"decision": [], "processed_at": STAMP}])
def test_invalid_request(mocks, body):
    assert invoices.handler(event(body), None)["statusCode"] == 400
    mocks[0].assert_not_called(); mocks[1].assert_not_called()


@pytest.mark.parametrize("bad", [None, item(tenant_id="victim"), item(invoice_id="other")])
def test_absent_or_wrong_owner(mocks, bad):
    mocks[0].return_value = bad
    assert invoices.handler(event(), None)["statusCode"] == 404
    mocks[1].assert_not_called()


@pytest.mark.parametrize("bad", [item(status="PROCESSING"), item(quality_assessment=None),
    item(quality_assessment={"schema_version": 1, "status": "NO_FLAGS"}),
    item(processed_at="stale"), item(execution_id=None)])
def test_ineligible(mocks, bad):
    mocks[0].return_value = bad
    assert invoices.handler(event(), None)["statusCode"] == 409
    mocks[1].assert_not_called()


def test_wrong_method(mocks):
    assert invoices.handler(event(method="DELETE"), None)["statusCode"] == 405
    mocks[0].assert_not_called(); mocks[1].assert_not_called()


def test_same_decision_replay(mocks):
    review = {"decision": "VERIFIED", "reviewer_sub": TENANT, "reviewed_at": STAMP}
    mocks[0].return_value = item(human_review=review)
    result = invoices.handler(event(), None)
    assert result["statusCode"] == 200 and json.loads(result["body"]) == review
    mocks[1].assert_not_called()


def test_competing_decision(mocks):
    mocks[0].return_value = item(human_review={"decision": "REJECTED", "reviewer_sub": TENANT})
    assert invoices.handler(event(), None)["statusCode"] == 409
    mocks[1].assert_not_called()


def test_concurrent_delete(mocks):
    mocks[0].side_effect = [item(), None]
    mocks[1].side_effect = ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
    assert invoices.handler(event(), None)["statusCode"] == 404


def test_concurrent_same_review(mocks):
    review = {"decision": "VERIFIED", "reviewer_sub": TENANT, "reviewed_at": STAMP}
    mocks[0].side_effect = [item(), item(human_review=review)]
    mocks[1].side_effect = ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
    assert json.loads(invoices.handler(event(), None)["body"]) == review


def test_provider_failure_sanitized(mocks):
    mocks[1].side_effect = ClientError({"Error": {"Code": "AccessDeniedException", "Message": "private detail"}}, "UpdateItem")
    result = invoices.handler(event(), None)
    assert result["statusCode"] == 500 and "private detail" not in result["body"]


def test_database_write_is_fenced_and_review_only(monkeypatch):
    table = Mock()
    monkeypatch.setattr(db, "invoices_table", table)
    review = db.record_invoice_review(TENANT, ID, "exec-1", STAMP, "VERIFIED")
    kwargs = table.update_item.call_args.kwargs
    assert kwargs["Key"] == {"tenant_id": TENANT, "invoice_id": ID}
    assert kwargs["UpdateExpression"] == "SET #review = :review"
    for condition in ("attribute_exists(invoice_id)", "tenant_id = :tenant", "execution_id = :execution",
                      "processed_at = :processed", "#status = :completed", "#quality.#qs = :required",
                      "#quality.#version = :version", "attribute_not_exists(#review)"):
        assert condition in kwargs["ConditionExpression"]
    assert review["reviewer_sub"] == TENANT and review["reviewed_at"].endswith("Z")
    assert kwargs["ExpressionAttributeValues"][":review"] == review
