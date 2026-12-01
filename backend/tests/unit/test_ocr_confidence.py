"""Confidence capture regression; no AWS service calls."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from boto3.dynamodb.types import TypeSerializer

LAMBDAS = Path(__file__).resolve().parents[2] / "lambdas"
sys.path.insert(0, str(LAMBDAS / "ocr"))
sys.path.insert(0, str(LAMBDAS))
from confidence import confidence_bps
from ocr_parser import parse_expense_document


def field(kind, text, value=95.123, label=89, typ=98):
    return {"Type": {"Text": kind, "Confidence": typ},
            "ValueDetection": {"Text": text, "Confidence": value},
            "LabelDetection": {"Confidence": label}}


def response(fields=None, rows=None):
    return {"ExpenseDocuments": [{"SummaryFields": fields or [],
        "LineItemGroups": [{"LineItems": [{"LineItemExpenseFields": r} for r in rows or []]}],
        "Blocks": [{"BlockType": "LINE", "Text": "invoice"}]}]}


@pytest.mark.parametrize("value,expected", [(0, 0), (100, 10000), (95.123, 9512),
    (0.29, 29), (None, None), (True, None), ("98", None), (-1, None), (101, None),
    (float("nan"), None), (float("inf"), None)])
def test_score_conversion(value, expected):
    assert confidence_bps(value) == expected


def test_separate_type_label_and_value():
    data, _ = parse_expense_document(response([field("TOTAL", "100")]))
    assert data["ocr_confidence"]["summary"]["total_amount"] == {
        "value_bps": 9512, "type_bps": 9800, "label_bps": 8900, "conflict": False}


def test_unknown_is_not_zero():
    data, _ = parse_expense_document(response([field("TOTAL", "100", 0)]))
    summary = data["ocr_confidence"]["summary"]
    assert summary["total_amount"]["value_bps"] == 0
    assert summary["vendor_name"]["value_bps"] is None


def test_conflicting_values_do_not_inherit_confidence():
    data, _ = parse_expense_document(response([field("TOTAL", "100"), field("TOTAL", "200", 99)]))
    score = data["ocr_confidence"]["summary"]["total_amount"]
    assert data["total_amount"] == "200"  # legacy selection, review policy deferred
    assert score["conflict"] and score["value_bps"] is None


def test_duplicate_same_value_uses_conservative_score():
    data, _ = parse_expense_document(response([field("TOTAL", "100", 99), field("TOTAL", "100", 80)]))
    assert data["ocr_confidence"]["summary"]["total_amount"]["value_bps"] == 8000


def test_duplicate_with_missing_score_is_unknown():
    data, _ = parse_expense_document(response([field("TOTAL", "100", 99), field("TOTAL", "100", None)]))
    assert data["ocr_confidence"]["summary"]["total_amount"]["value_bps"] is None


def test_blank_final_candidate_does_not_borrow_prior_score():
    data, _ = parse_expense_document(response([field("TOTAL", "100"), field("TOTAL", "", 99)]))
    assert data["ocr_confidence"]["summary"]["total_amount"]["value_bps"] is None


def test_row_alignment_when_empty_row_is_skipped():
    data, _ = parse_expense_document(response(rows=[[field("QUANTITY", "2")],
        [field("ITEM", "a", 91), field("PRICE", "5")], [field("ITEM", "a", 75)]]))
    rows = data["ocr_confidence"]["line_items"]
    assert len(rows) == len(data["line_items"]) == 2
    assert [r["item"]["value_bps"] for r in rows] == [9100, 7500]
    assert rows[0]["quantity"]["value_bps"] is None


def test_empty_document_has_unknown_evidence():
    data, _ = parse_expense_document({})
    assert data["ocr_confidence"]["expense_document_count"] == 0
    assert data["ocr_confidence"]["summary"]["total_amount"]["value_bps"] is None


def test_multiple_document_count_preserved_without_merging():
    r = response([field("TOTAL", "100")]); r["ExpenseDocuments"] += response([field("TOTAL", "200")])["ExpenseDocuments"]
    data, _ = parse_expense_document(r)
    assert data["total_amount"] == "100" and data["ocr_confidence"]["expense_document_count"] == 2


def load_handler(name, relative):
    spec = importlib.util.spec_from_file_location(name, LAMBDAS / relative)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture
def event():
    return {"tenant_id": "tenant", "invoice_id": "invoice", "job_id": "job",
            "execution_id": "execution", "s3_key": "invoices/tenant/invoice.png",
            "bucket": "uploads", "object_version": "v1"}


def test_sync_output_captures_confidence(monkeypatch, event):
    module = load_handler("confidence_sync_handler", "ocr/handler.py")
    monkeypatch.setattr(module, "update_job_status", Mock())
    monkeypatch.setattr(module, "textract", Mock(analyze_expense=Mock(return_value=response([field("TOTAL", "100")]))))
    out = module.handler(event, None)
    assert out["ocr_data"]["ocr_confidence"]["summary"]["total_amount"]["value_bps"] == 9512
    assert module.textract.analyze_expense.call_args.kwargs["Document"]["S3Object"]["Version"] == "v1"


def test_sync_oversized_output_fails_without_truncation(monkeypatch, event):
    module = load_handler("confidence_sync_size_handler", "ocr/handler.py")
    monkeypatch.setattr(module, "update_job_status", Mock())
    monkeypatch.setattr(module, "textract", Mock(analyze_expense=Mock(return_value=response([field("TOTAL", "x" * 50000)]))))
    with pytest.raises(module.OCRError, match="payload"):
        module.handler(event, None)


def test_async_output_captures_same_evidence(event):
    module = load_handler("confidence_async_handler", "ocr/async_handler.py")
    page = {"summary_fields": [field("TOTAL", "100")], "line_item_groups": []}
    pages = {"page_count": 1, "review_required": False, "expense_pages": [page],
             "page_text": [{"lines": [{"text": "Total 100"}]}]}
    out = module._bounded_output(event, pages, 1)
    assert out["ocr_data"]["ocr_confidence"]["summary"]["total_amount"]["value_bps"] == 9512


@pytest.mark.parametrize("with_metadata", [True, False])
def test_store_preserves_optional_dynamodb_serializable_evidence(monkeypatch, event, with_metadata):
    module = load_handler("confidence_store_handler", "store_results/handler.py")
    data, _ = parse_expense_document(response([field("TOTAL", "100")]))
    if not with_metadata:
        data.pop("ocr_confidence")
    monkeypatch.setattr(module, "get_invoice", Mock(return_value=None))
    monkeypatch.setattr(module, "update_job_status", Mock())
    monkeypatch.setattr(module, "_save_text_to_s3", Mock(return_value=""))
    monkeypatch.setattr(module, "_publish_event", Mock())
    save = Mock(return_value=True)
    monkeypatch.setattr(module, "complete_processing_job", save)
    module.handler({**event, "ocr_data": data}, None)
    item = save.call_args.args[0]
    assert ("ocr_confidence" in item) is with_metadata
    if with_metadata:
        assert item["ocr_confidence"] == data["ocr_confidence"]
        TypeSerializer().serialize(item["ocr_confidence"])
