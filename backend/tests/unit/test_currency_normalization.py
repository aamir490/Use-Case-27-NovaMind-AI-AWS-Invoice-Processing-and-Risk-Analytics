"""Currency and exact amount normalization; mocked AWS clients only."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from boto3.dynamodb.types import TypeSerializer

LAMBDAS = Path(__file__).resolve().parents[2] / "lambdas"
sys.path.insert(0, str(LAMBDAS / "ocr"))
sys.path.insert(0, str(LAMBDAS))
from currency_normalization import amount_minor
from ocr_parser import parse_expense_document


def field(kind, raw, code=None, confidence=99):
    f = {"Type": {"Text": kind}, "ValueDetection": {"Text": raw}}
    if code is not None:
        f["Currency"] = {"Code": code, "Confidence": confidence}
    return f


def response(fields, rows=None):
    return {"ExpenseDocuments": [{"SummaryFields": fields,
        "LineItemGroups": [{"LineItems": [{"LineItemExpenseFields": row} for row in (rows or [])]}]}]}


@pytest.mark.parametrize("raw,code,expected", [
    ("₹1,23,456.78", "INR", 12345678), ("INR 1,234.5", "INR", 123450),
    ("Rs. 10", "INR", 1000), ("US$ 1,234.56", "USD", 123456),
    ("100 USD", "USD", 10000), ("($2.50)", "USD", -250),
    ("INR -15.25", "INR", -1525), ("0", "USD", 0),
    ("1,23,456", "USD", None), ("12,34", "INR", None),
    ("1.234", "USD", None), ("1e3", "USD", None),
    ("EUR 100", "USD", None), ("₹100", "USD", None),
    ("$10", "INR", None), ("1.000,00", "USD", None),
    ("9999999999999", "USD", None), ("100", "UNKNOWN", None),
    ("- -100", "USD", None), ("12 USD INR", "USD", None),
])
def test_exact_amounts(raw, code, expected):
    assert amount_minor(raw, code) == expected


@pytest.mark.parametrize("fields,expected,status", [
    ([field("TOTAL", "₹100")], "INR", "RESOLVED"),
    ([field("TOTAL", "100", "USD")], "USD", "RESOLVED"),
    ([field("TOTAL", "$100")], "UNKNOWN", "UNKNOWN"),
    ([field("TOTAL", "Rs. 100")], "UNKNOWN", "UNKNOWN"),
    ([field("TOTAL", "100")], "UNKNOWN", "UNKNOWN"),
    ([field("TOTAL", "100", "INR", 89.99)], "UNKNOWN", "LOW_CONFIDENCE"),
    ([field("TOTAL", "100", "INR", 90)], "INR", "RESOLVED"),
    ([field("TOTAL", "₹100", "USD", 10)], "UNKNOWN", "CONFLICT"),
    ([field("TOTAL", "EUR 100")], "UNKNOWN", "UNSUPPORTED"),
    ([field("TOTAL", "INR 100"), field("TAX", "$10")], "UNKNOWN", "CONFLICT"),
    ([field("TOTAL", "USD 100"), field("TAX", "$10")], "USD", "RESOLVED"),
    ([field("TOTAL", "100"), field("VENDOR_NAME", "USD")], "UNKNOWN", "UNKNOWN"),
])
def test_currency_evidence(fields, expected, status):
    data, _ = parse_expense_document(response(fields))
    assert data["currency"] == expected
    assert data["currency_details"]["status"] == status
    assert data["total_amount"] == fields[0]["ValueDetection"]["Text"]
    if expected == "UNKNOWN":
        assert data["currency_details"]["summary_minor"]["total_amount"] is None


def test_raw_and_normalized_amounts_keep_row_alignment():
    data, _ = parse_expense_document(response([field("TOTAL", "INR 1,200.50"), field("TAX", "200.50")], [
        [field("ITEM", "Widget"), field("PRICE", "1,000")],
        [field("ITEM", "Fee"), field("PRICE", "200.50")]]))
    detail = data["currency_details"]
    assert detail["summary_minor"] == {"total_amount": 120050, "subtotal": None, "tax": 20050}
    assert detail["line_item_price_minor"] == [100000, 20050]
    assert data["line_items"][0]["price"] == "1,000"
    TypeSerializer().serialize(detail)


def test_conflicting_amounts_have_no_normalized_value():
    data, _ = parse_expense_document(response([field("TOTAL", "INR 100"), field("TOTAL", "INR 200")]))
    assert data["currency_details"]["summary_minor"]["total_amount"] is None
    assert "CONFLICTING_AMOUNT" in data["currency_details"]["review_reasons"]


def test_invalid_amount_is_flagged():
    data, _ = parse_expense_document(response([field("TOTAL", "INR 100.001")]))
    assert data["currency_details"]["summary_minor"]["total_amount"] is None
    assert "INVALID_AMOUNT_FORMAT" in data["currency_details"]["review_reasons"]


def test_multiple_documents_are_not_combined():
    r = response([field("TOTAL", "INR 100")])
    r["ExpenseDocuments"] *= 2
    data, _ = parse_expense_document(r)
    assert data["currency"] == "UNKNOWN"
    assert "EXPENSE_DOCUMENT_COUNT_NOT_ONE" in data["currency_details"]["review_reasons"]


def test_empty_document_does_not_default_usd():
    data, _ = parse_expense_document({})
    assert data["currency"] == "UNKNOWN"
    assert data["currency_details"]["status"] == "UNKNOWN"


def load_handler(name, path):
    spec = importlib.util.spec_from_file_location(name, LAMBDAS / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_async_path_retains_currency_evidence():
    m = load_handler("currency_async_handler", "ocr/async_handler.py")
    pages = {"page_count": 1, "review_required": False,
             "expense_pages": [{"summary_fields": [field("TOTAL", "100", "INR")], "line_item_groups": []}],
             "page_text": [{"lines": [{"text": "Total 100"}]}]}
    out = m._bounded_output({"invoice_id": "inv"}, pages, 1)
    assert out["ocr_data"]["currency_details"]["summary_minor"]["total_amount"] == 10000


@pytest.mark.parametrize("has_metadata", [True, False])
def test_store_preserves_metadata_and_unknown_fallback(monkeypatch, has_metadata):
    m = load_handler("currency_store_handler", "store_results/handler.py")
    data, _ = parse_expense_document(response([field("TOTAL", "₹100")]))
    if not has_metadata:
        data.pop("currency_details")
        data.pop("currency")
    monkeypatch.setattr(m, "get_invoice", Mock(return_value=None))
    monkeypatch.setattr(m, "update_job_status", Mock())
    monkeypatch.setattr(m, "_save_text_to_s3", Mock(return_value=""))
    monkeypatch.setattr(m, "_publish_event", Mock())
    save = Mock(return_value=True)
    monkeypatch.setattr(m, "complete_processing_job", save)
    m.handler({"invoice_id": "inv", "tenant_id": "tenant", "job_id": "job", "s3_key": "key",
               "execution_id": "exec", "object_version": "v1", "ocr_data": data,
               "financial_summary": "Deterministic assessment.",
               "ai_result": {"analysis_status": "UNAVAILABLE"}}, None)
    item = save.call_args.args[0]
    assert item["currency"] == ("INR" if has_metadata else "UNKNOWN")
    assert ("currency_details" in item) is has_metadata
    if has_metadata:
        assert item["currency_details"] == data["currency_details"]
        TypeSerializer().serialize(item["currency_details"])
    assert item["advanced_details"] == data["advanced_details"]
    assert item["financial_summary"] == "Deterministic assessment."
    assert item["ai_analysis_status"] == "UNAVAILABLE"
