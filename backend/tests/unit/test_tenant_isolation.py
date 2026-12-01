"""Focused authorization tests for invoice and processing-job endpoints."""
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../lambdas"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../lambdas/api"))

import invoices
from shared import db


def _event(tenant_id=None, *, method="GET", path="/invoices/inv-1/status"):
    event = {
        "httpMethod": method,
        "path": path,
        "pathParameters": {"id": "inv-1"},
    }
    if tenant_id is not None:
        event["requestContext"] = {"authorizer": {"claims": {"sub": tenant_id}}}
    return event


def _body(response):
    return json.loads(response["body"])


def test_status_returns_job_only_for_the_authenticated_tenant(monkeypatch):
    monkeypatch.setattr(invoices, "get_invoice", lambda tenant, invoice: None)
    seen = {}

    def get_job(job_id, tenant_id):
        seen.update(job_id=job_id, tenant_id=tenant_id)
        return {"tenant_id": "tenant-a", "status": "PROCESSING", "stage": "OCR"}

    monkeypatch.setattr(invoices, "get_job", get_job)

    response = invoices.handler(_event("tenant-a"), None)

    assert response["statusCode"] == 200
    assert _body(response)["status"] == "PROCESSING"
    assert seen == {"job_id": "job_inv-1", "tenant_id": "tenant-a"}


def test_cross_tenant_job_status_is_indistinguishable_from_unknown_job(monkeypatch):
    monkeypatch.setattr(invoices, "get_invoice", lambda tenant, invoice: None)
    monkeypatch.setattr(invoices, "get_job", lambda job_id, tenant_id: None)

    cross_tenant = invoices.handler(_event("tenant-a"), None)
    unknown = invoices.handler(_event("tenant-a"), None)

    assert cross_tenant["statusCode"] == unknown["statusCode"] == 404
    assert _body(cross_tenant) == _body(unknown) == {"error": "Invoice not found"}


def test_job_lookup_filters_a_different_tenant(monkeypatch):
    class JobsTable:
        def get_item(self, **kwargs):
            assert kwargs == {"Key": {"job_id": "job_inv-1"}, "ConsistentRead": True}
            return {"Item": {"job_id": "job_inv-1", "tenant_id": "tenant-b"}}

    monkeypatch.setattr(db, "jobs_table", JobsTable())

    assert db.get_job("job_inv-1", "tenant-a") is None


def test_missing_verified_identity_is_rejected_before_invoice_lookup(monkeypatch):
    monkeypatch.setattr(
        invoices,
        "get_invoice",
        lambda *_: pytest.fail("database must not be queried without a verified identity"),
    )

    response = invoices.handler(_event(), None)

    assert response["statusCode"] == 401
    assert _body(response) == {"error": "Unauthorized"}


def test_cross_tenant_delete_does_not_mutate(monkeypatch):
    monkeypatch.setattr(invoices, "get_invoice", lambda tenant, invoice: None)
    monkeypatch.setattr(invoices, "get_job", lambda *_: None)
    monkeypatch.setattr(
        invoices,
        "request_invoice_deletion",
        lambda *_: pytest.fail("cross-tenant invoice must not be deleted"),
    )

    response = invoices.handler(_event("tenant-a", method="DELETE", path="/invoices/inv-1"), None)

    assert response["statusCode"] == 404
    assert _body(response) == {"error": "Invoice not found"}


def test_internal_job_update_requires_matching_tenant(monkeypatch):
    calls = []

    class JobsTable:
        def update_item(self, **kwargs):
            calls.append(kwargs)

    monkeypatch.setattr(db, "jobs_table", JobsTable())

    assert db.update_job_status("job_inv-1", "tenant-a", "PROCESSING", "OCR", execution_id="exec-1")

    assert calls[0]["Key"] == {"job_id": "job_inv-1"}
    assert "tenant_id = :tenant" in calls[0]["ConditionExpression"]
    assert "execution_id = :execution" in calls[0]["ConditionExpression"]
    assert "#status = :active" in calls[0]["ConditionExpression"]
    assert calls[0]["ExpressionAttributeValues"][":tenant"] == "tenant-a"
