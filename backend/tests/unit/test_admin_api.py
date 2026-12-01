"""Admin metrics reject ordinary Cognito users and expose aggregates only."""
import importlib.util
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "lambdas"
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")
spec = importlib.util.spec_from_file_location("admin_api_test", ROOT / "api" / "admin.py")
admin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(admin)


def event(groups=None):
    claims = {} if groups is None else {"cognito:groups": groups}
    return {"requestContext": {"authorizer": {"claims": claims}}}


def test_admin_metrics_reject_missing_or_non_admin_group(monkeypatch):
    monkeypatch.setattr(admin, "_count_jobs", lambda: (_ for _ in ()).throw(AssertionError("must not query")))
    assert admin.handler(event(), None)["statusCode"] == 401
    assert admin.handler(event("ordinary-users"), None)["statusCode"] == 401


def test_admin_metrics_return_aggregates_not_invoice_content(monkeypatch):
    monkeypatch.setattr(admin, "_count_jobs", lambda: {"COMPLETED": 4, "FAILED": 1, "DELETED": 3,
                                                       "DELETING": 2, "UNEXPECTED": 1})
    monkeypatch.setattr(admin, "_pending_reviews", lambda: 2)
    monkeypatch.setattr(admin, "_llmops_metrics", lambda: {"request_count": 1})
    response = admin.handler(event("invoice-admins"), None)
    assert response["statusCode"] == 200
    assert "invoice" not in response["body"].lower()
    assert '"deleted": 3' in response["body"]
    assert '"deletion_pending": 2' in response["body"]
    assert '"unknown": 1' in response["body"]



def test_admin_scans_are_bounded(monkeypatch):
    calls = []
    def scan(**kwargs):
        calls.append(kwargs)
        return {"Items": [{"status": "COMPLETED"}], "LastEvaluatedKey": {"job_id": "next"}}
    monkeypatch.setattr(admin.jobs_table, "scan", scan)
    assert admin.handler(event("invoice-admins"), None)["statusCode"] >= 400
    assert len(calls) == admin.MAX_SCAN_PAGES
