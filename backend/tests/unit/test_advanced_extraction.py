"""Advanced OCR evidence without financial inference; all AWS calls mocked."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import Mock
import pytest
from boto3.dynamodb.types import TypeSerializer

LAMBDAS = Path(__file__).resolve().parents[2] / "lambdas"
sys.path.insert(0, str(LAMBDAS / "ocr"))
sys.path.insert(0, str(LAMBDAS))
from ocr_parser import parse_expense_document
from advanced_extraction import advanced_details


def f(kind, raw, label=None, confidence=98.12):
    field = {"Type": {"Text": kind, "Confidence": 99}, "ValueDetection": {"Text": raw, "Confidence": confidence}}
    if label is not None:
        field["LabelDetection"] = {"Text": label, "Confidence": 97}
    return field


def doc(fields=(), rows=()):
    return {"SummaryFields": list(fields), "LineItemGroups": [{"LineItems": [{"LineItemExpenseFields": row} for row in rows]}]}


@pytest.mark.parametrize("kind,key", [("VENDOR_GST_NUMBER", "vendor_gstin"), ("RECEIVER_GST_NUMBER", "customer_gstin"),
    ("VENDOR_ADDRESS", "vendor_address"), ("RECEIVER_ADDRESS", "customer_address"),
    ("RECEIVER_NAME", "customer_name"), ("PO_NUMBER", "purchase_order_number"), ("PAYMENT_TERMS", "payment_terms"),
    ("AMOUNT_DUE", "amount_due"), ("AMOUNT_PAID", "amount_paid"), ("DISCOUNT", "discount"),
    ("SHIPPING_HANDLING_CHARGE", "shipping"), ("SERVICE_CHARGE", "service_charge"), ("PRIOR_BALANCE", "prior_balance")])
def test_standard_summary(kind, key):
    value = advanced_details([doc([f(kind, "value")])])["summary"][key]
    assert value == {"raw": "value", "value_bps": 9812, "type_bps": 9900, "label_bps": None, "conflict": False}


@pytest.mark.parametrize("kind,label,key", [("OTHER", "HSN/SAC:", "hsn_sac"), ("PRODUCT_CODE", "HSN Code", "hsn_sac"),
    ("OTHER", "UOM", "unit_of_measure"), ("UNIT_PRICE", None, "unit_price"), ("PRICE", None, "line_total"),
    ("OTHER", "Discount amount", "discount"), ("OTHER", "CGST amount", "cgst"), ("TAX", "IGST", "igst"),
    ("PRODUCT_CODE", None, "product_code"), ("QUANTITY", None, "quantity")])
def test_row_fields(kind, label, key):
    out = advanced_details([doc(rows=[[f(kind, "100", label)]])])
    assert out["line_items"][0]["fields"][key]["raw"] == "100"


def test_party_roles_and_generic_fields_not_guessed():
    out = advanced_details([doc([f("OTHER", "abc", "GSTIN"), f("ADDRESS", "here"), f("OTHER", "x", "Rate"), f("OTHER", "vendor", "Vendor GSTIN")])])
    assert set(out["summary"]) == {"vendor_gstin"}


def test_tax_component_not_aggregate():
    out = advanced_details([doc([f("TAX", "10", "CGST"), f("OTHER", "10", "SGST"), f("TAX", "20", "Total tax")])])
    assert {k: v["raw"] for k, v in out["summary"].items()} == {"cgst": "10", "sgst": "10", "tax": "20"}
    assert out["status"] == "REVIEW_REQUIRED"


def test_conflicting_values_not_selected():
    out = advanced_details([doc([f("TOTAL", "100"), f("TOTAL", "200")])])
    assert out["summary"]["total"]["raw"] is None
    assert out["summary"]["total"]["value_bps"] is None
    assert out["summary"]["total"]["conflict"] is True
    assert out["review_reasons"] == ["CONFLICTING_FIELD:total"]


def test_identical_values_use_lowest_confidence():
    out = advanced_details([doc([f("TOTAL", "100"), f("TOTAL", "100", confidence=90)])])
    assert out["summary"]["total"]["value_bps"] == 9000


@pytest.mark.parametrize("documents", [[], [doc(), doc()]])
def test_ambiguous_expense_count(documents):
    out = advanced_details(documents)
    assert out["status"] == "REVIEW_REQUIRED" and not out["summary"] and not out["line_items"]


def test_row_alignment_and_no_deduplication():
    r = [f("ITEM", "Widget"), f("PRICE", "10"), f("UNIT_PRICE", "5")]
    data, _ = parse_expense_document({"ExpenseDocuments": [doc(rows=[[f("OTHER", "1234", "HSN")], r, r])]})
    out = data["advanced_details"]
    assert [x["legacy_row_index"] for x in out["line_items"]] == [None, 0, 1]
    assert len(data["line_items"]) == 2
    assert data["line_items"][0] == {"item": "Widget", "price": "10", "quantity": ""}
    assert "ROW_NOT_IN_LEGACY_ITEMS" in out["review_reasons"]
    TypeSerializer().serialize(out)


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, LAMBDAS / path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_async_shared_parser():
    m = load("advanced_async_handler", "ocr/async_handler.py")
    pages = {"page_count": 1, "review_required": False,
             "expense_pages": [{"summary_fields": [f("TOTAL", "INR 100"), f("VENDOR_GST_NUMBER", "ABC")], "line_item_groups": []}],
             "page_text": [{"lines": [{"text": "Total INR 100"}]}]}
    out = m._bounded_output({"invoice_id": "inv"}, pages, 1)
    assert out["ocr_data"]["advanced_details"]["summary"]["vendor_gstin"]["raw"] == "ABC"


@pytest.mark.parametrize("has_metadata", [True, False])
def test_store_compatibility(monkeypatch, has_metadata):
    m = load("advanced_store_handler", "store_results/handler.py")
    data, _ = parse_expense_document({"ExpenseDocuments": [doc([f("TOTAL", "INR 100")])]})
    if not has_metadata:
        data.pop("advanced_details")
    for k, value in {"get_invoice": Mock(return_value=None), "update_job_status": Mock(),
                     "_save_text_to_s3": Mock(return_value=""), "_publish_event": Mock(),
                     "complete_processing_job": Mock(return_value=True)}.items():
        monkeypatch.setattr(m, k, value)
    m.handler({"invoice_id": "inv", "tenant_id": "tenant", "job_id": "job", "s3_key": "key",
               "execution_id": "exec", "object_version": "v1", "ocr_data": data}, None)
    item = m.complete_processing_job.call_args.args[0]
    assert ("advanced_details" in item) is has_metadata
    if has_metadata:
        assert item["advanced_details"] == data["advanced_details"]
        TypeSerializer().serialize(item["advanced_details"])
