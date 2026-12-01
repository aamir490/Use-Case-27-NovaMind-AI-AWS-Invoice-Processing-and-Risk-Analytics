"""Currency-separated summary totals and bounded UTC risk trend."""
import importlib.util
import json
import os
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2] / "lambdas"
os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")
spec = importlib.util.spec_from_file_location("currency_analytics", ROOT / "api" / "analytics.py")
analytics = importlib.util.module_from_spec(spec)
spec.loader.exec_module(analytics)


def test_summary_keeps_currency_totals_separate(monkeypatch):
    monkeypatch.setattr(analytics, "_get_all_invoices", lambda _: [
        {"status": "COMPLETED", "risk_level": "LOW", "risk_score": 5, "processing_time_ms": 1,
         "currency_details": {"code": "INR", "status": "RESOLVED", "summary_minor": {"total_amount": 12345}}},
        {"status": "COMPLETED", "risk_level": "LOW", "risk_score": 5, "processing_time_ms": 1,
         "currency_details": {"code": "USD", "status": "RESOLVED", "summary_minor": {"total_amount": 678}}},
        {"status": "COMPLETED", "risk_level": None, "risk_score": 0, "processing_time_ms": 1,
         "currency_details": {"code": "NPR", "status": "UNSUPPORTED", "summary_minor": {"total_amount": 99}}},
    ])
    body = json.loads(analytics._summary("tenant", {})["body"])
    assert body["currency_totals"] == {"INR": {"invoice_count": 1, "total_minor": 12345},
                                       "USD": {"invoice_count": 1, "total_minor": 678}}


def test_risk_trend_has_exactly_last_thirty_utc_days(monkeypatch):
    monkeypatch.setattr(analytics, "_get_all_invoices", lambda _: [
        {"status": "COMPLETED", "processed_at": "2026-10-01T00:00:00Z", "risk_score": 99,
         "risk_assessment": {"status": "ASSESSED"}},
        {"status": "COMPLETED", "processed_at": "2026-11-29T23:59:00Z", "risk_score": 20,
         "risk_assessment": {"status": "ASSESSED"}},
    ])
    response = analytics._risk_trend("tenant", {}, datetime(2026, 11, 29, tzinfo=timezone.utc))
    trend = json.loads(response["body"])["trend"]
    assert len(trend) == 1
    assert trend[-1] == {"date": "2026-11-29", "avg_risk_score": 20.0, "count": 1}
