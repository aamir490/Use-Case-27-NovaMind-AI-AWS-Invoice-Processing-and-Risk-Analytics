"""Phase 18B reliability regressions using anonymized synthetic evidence."""
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "lambdas"
sys.path[:0] = [str(ROOT / "ocr"), str(ROOT / "risk_scoring"), str(ROOT)]
from ocr_parser import parse_expense_document
from reconciliation import gstin_status, reconcile_invoice
from rules import assess_risk


def field(kind, raw, label=None):
    value = {"Type": {"Text": kind}, "ValueDetection": {"Text": raw}}
    if label:
        value["LabelDetection"] = {"Text": label}
    return value


def response(fields, lines=()):
    return {"ExpenseDocuments": [{"SummaryFields": fields, "LineItemGroups": [],
        "Blocks": [{"BlockType": "LINE", "Text": line} for line in lines]}]}


@pytest.mark.parametrize("declaration,expected", [("Currency: INR", "INR"), ("Currency: USD", "USD"),
    ("Amount in words: Indian Rupees One Hundred Only", "INR"),
    ("Amount in words: US Dollars One Hundred Only", "USD")])
def test_explicit_currency_text_resolves(declaration, expected):
    data, _ = parse_expense_document(response([field("TOTAL", "100.00")], [declaration]))
    assert data["currency"] == expected
    assert data["currency_details"]["evidence"]


@pytest.mark.parametrize("raw", ["Rs. 100", "$100"])
def test_ambiguous_currency_markers_stay_unresolved(raw):
    data, _ = parse_expense_document(response([field("TOTAL", raw)]))
    assert data["currency"] == "UNKNOWN"


def test_generic_rupees_in_words_does_not_imply_inr():
    data, _ = parse_expense_document(response([field("TOTAL", "100")], ["Rupees One Hundred Only"]))
    assert data["currency"] == "UNKNOWN"


def test_conflicting_and_unsupported_currency_stay_out_of_supported_totals():
    conflict, _ = parse_expense_document(response([field("TOTAL", "₹100"), field("TAX", "US$ 2")]))
    npr, _ = parse_expense_document(response([field("TOTAL", "NPR 100")]))
    assert conflict["currency_details"]["status"] == "CONFLICT"
    assert npr["currency_details"]["status"] == "UNSUPPORTED"
    assert npr["currency_details"]["summary_minor"]["total_amount"] is None


def test_indian_and_us_document_context_is_explicit():
    indian, _ = parse_expense_document(response([field("TOTAL", "₹100")], ["GSTIN: 27AAPFU0939F1ZV", "India"]))
    us, _ = parse_expense_document(response([field("TOTAL", "US$ 100")], ["Demo Vendor, United States of America"]))
    assert indian["document_context"]["country_hint"] == "IN"
    assert us["document_context"]["country_hint"] == "US"


def test_nepal_vat_npr_and_miti_are_preserved_without_due_date_aliasing():
    fields = [field("VENDOR_ADDRESS", "Kathmandu, Nepal"), field("DUE_DATE", "21/03/2081"), field("TOTAL", "NPR 100")]
    lines = ["Kathmandu, Nepal", "VAT Reg. No: 610 282 856", "Miti: 21/03/2081", "NPR 100"]
    data, _ = parse_expense_document(response(fields, lines))
    assert data["currency_details"]["status"] == "UNSUPPORTED"
    assert data["document_context"]["tax_registration_number"] == "610282856"
    assert data["document_context"]["alternate_calendar_date"] == "21/03/2081"
    assert data["due_date"] is None


def test_customer_address_alone_does_not_assign_vendor_jurisdiction():
    data, _ = parse_expense_document(response([field("RECEIVER_ADDRESS", "India"), field("TOTAL", "100")],
                                               ["Customer address: India", "Total 100"]))
    assert not data.get("document_context", {}).get("country_hint")


def invoice(summary, rows=(), currency="UNKNOWN", country="IN"):
    return {"invoice_number": "SYN-001", "vendor_name": "Synthetic Vendor", "receipt_date": "2026-11-30",
        "total_amount": (summary.get("total") or {}).get("raw"), "currency_details": {"code": currency, "status": "UNKNOWN", "summary_minor": {}},
        "document_context": {"country_hint": country}, "advanced_details": {"summary": summary, "line_items": list(rows)}}


def explicit_adjustments():
    return {"discount": {"raw": "0"}, "shipping": {"raw": "0"}, "service_charge": {"raw": "0"}}


def test_gst_components_derive_combined_tax_with_provenance_and_reconcile_total():
    data = invoice({"subtotal": {"raw": "16278"}, "total": {"raw": "17090"},
                    "cgst": {"raw": "406"}, "sgst": {"raw": "406"}, **explicit_adjustments()})
    result = reconcile_invoice(data, "2026-11-30")
    assert result["derived_values"]["tax_minor"]["value"] == 81200
    assert result["amounts_minor"]["expected_total"] == 1709000
    assert not result["findings"]


def test_weight_rate_basis_never_uses_bag_count():
    rows = [{"row_index": 0, "legacy_row_index": 0, "fields": {
        "bag_count": {"raw": "70"}, "quantity": {"raw": "70"}, "net_weight": {"raw": "2713"},
        "unit_of_measure": {"raw": "kg"}, "unit_price": {"raw": "6"},
        "rate_basis": {"raw": "per kg"}, "line_total": {"raw": "16278"}}}]
    result = reconcile_invoice(invoice({}, rows), "2026-11-30")
    assert result["line_checks"][0]["status"] == "MATCH"
    assert result["line_checks"][0]["expected_minor"] == 1627800


def test_unknown_currency_large_total_difference_is_review_discrepancy():
    data = invoice({"subtotal": {"raw": "67553"}, "tax": {"raw": "3377"}, "total": {"raw": "709301"}})
    result = reconcile_invoice(data, "2026-11-30")
    assert result["status"] == "REVIEW_REQUIRED"
    assert result["discrepancies"][0]["type"] == "UNEXPLAINED_TOTAL_DISCREPANCY"
    assert not any(item["type"] == "TOTAL_RECONCILIATION_MISMATCH" for item in result["findings"])


def test_missing_adjustments_are_not_fabricated_or_confirmed_errors():
    data = invoice({"subtotal": {"raw": "100"}, "tax": {"raw": "5"}, "total": {"raw": "110"}})
    result = reconcile_invoice(data, "2026-11-30")
    assert "INCOMPLETE_ADJUSTMENT_EVIDENCE" in result["review_reasons"]
    assert not result["findings"]


def test_tax_percentage_is_not_a_monetary_amount():
    result = reconcile_invoice(invoice({"subtotal": {"raw": "100"}, "tax": {"raw": "5%"}, "total": {"raw": "105"}}))
    assert result["amounts_minor"]["tax_extracted"] is None


def test_gstin_checksum_is_syntax_only_and_context_bound():
    assert gstin_status("27AAPFU0939F1ZV") == "VALID_CHECKSUM"
    assert gstin_status("27 AAPFU0939F1ZV") == "VALID_CHECKSUM"
    assert gstin_status("27AAPFU0939F1Z0") == "INVALID_CHECKSUM"
    assert gstin_status(None) == "MISSING"
    assert gstin_status("27AAPFU0939F1ZV", conflicting=True) == "CONFLICTING_EVIDENCE"
    assert gstin_status("27AAPFU0939F1ZV", applicable=False) == "NOT_APPLICABLE"
    non_indian = reconcile_invoice(invoice({"vendor_gstin": {"raw": "27AAPFU0939F1Z0"}}, country="US"))
    assert non_indian["gstin"]["vendor"] == "NOT_APPLICABLE"
    assert assess_risk(invoice({"vendor_gstin": {"raw": "27AAPFU0939F1ZV"}}), [])["score"] == 0


def test_mixed_currency_evidence_blocks_arithmetic():
    data = invoice({"subtotal": {"raw": "INR 100"}, "tax": {"raw": "INR 5"},
                    "total": {"raw": "USD 105"}, **explicit_adjustments()})
    result = reconcile_invoice(data, "2026-11-30")
    assert "MIXED_CURRENCY_EVIDENCE" in result["review_reasons"]
    assert "TOTAL_ARITHMETIC" in result["check_coverage"]["insufficient"]
    assert not result["findings"]


def test_explicit_adjustment_is_applied_even_when_subtotal_plus_tax_equals_total():
    data = invoice({"subtotal": {"raw": "100"}, "tax": {"raw": "5"}, "total": {"raw": "105"},
                    "discount": {"raw": "10"}, "shipping": {"raw": "0"}, "service_charge": {"raw": "0"}})
    result = reconcile_invoice(data, "2026-11-30")
    assert result["amounts_minor"]["expected_total"] == 9500
    assert any(item["type"] == "TOTAL_RECONCILIATION_MISMATCH" for item in result["findings"])


def test_ordinary_quantity_rate_and_ambiguous_weight_basis_coverage():
    ordinary = [{"row_index": 0, "fields": {"quantity": {"raw": "3"}, "unit_price": {"raw": "20"}, "line_total": {"raw": "60"}}}]
    ambiguous = [{"row_index": 0, "fields": {"quantity": {"raw": "3"}, "net_weight": {"raw": "12 kg"}, "unit_price": {"raw": "20"}, "line_total": {"raw": "60"}}}]
    assert reconcile_invoice(invoice({}, ordinary))["line_checks"][0]["status"] == "MATCH"
    incomplete = reconcile_invoice(invoice({}, ambiguous))
    assert incomplete["line_checks"][0]["status"] == "INSUFFICIENT_EVIDENCE"


def test_derived_gst_conflict_is_confirmed_once():
    data = invoice({"tax": {"raw": "700"}, "cgst": {"raw": "406"}, "sgst": {"raw": "406"}})
    result = reconcile_invoice(data)
    assert [item["type"] for item in result["findings"]].count("GST_COMPONENT_MISMATCH") == 1


def test_uncalibrated_malformed_gstin_requires_review_without_checksum_points():
    data = invoice({"vendor_gstin": {"raw": "27A?PFU0939F1ZV"}})
    data["ocr_provider"] = "bedrock_nova"
    result = assess_risk(data, [], "2026-11-30")
    assert result["financial_reconciliation"]["gstin"]["vendor"] == "INVALID_FORMAT"
    assert not any(item["type"] == "GSTIN_CHECKSUM_INVALID" for item in result["confirmed_findings"])
    assert result["score"] == 0


@pytest.mark.parametrize("receipt", ["2026-11-29", "2026-11-30"])
def test_past_and_current_dates_do_not_get_future_findings(receipt):
    data = invoice({}); data["receipt_date"] = receipt
    result = reconcile_invoice(data, "2026-11-30")
    assert not any(item["type"] == "FUTURE_INVOICE_DATE" for item in result["findings"])


def test_unconfirmed_ai_observations_score_zero_and_insufficient_is_unassessed():
    result = assess_risk(invoice({}), [{"type": "OTHER", "severity": "HIGH", "description": "Unconfirmed", "field": None}], "2026-11-30")
    assert result["score"] == 0
    assert result["explanation"]["components"][0]["points"] == 0
    assert result["risk_assessment"]["status"] == "INSUFFICIENT_EVIDENCE"
    assert result["level"] is None


def test_complete_coverage_requires_every_applicable_check():
    data = invoice({"subtotal": {"raw": "100"}, "tax": {"raw": "5"}, "total": {"raw": "105"},
                    "vendor_gstin": {"raw": "27AAPFU0939F1ZV"}, **explicit_adjustments()})
    result = assess_risk(data, [], "2026-11-30")
    assert result["risk_assessment"]["coverage"] == "COMPLETE"
    assert result["risk_assessment"]["status"] == "ASSESSED"
    assert result["score"] == 0 and result["level"] == "LOW"


def test_semantically_identical_ai_observations_are_deduplicated_only():
    result = assess_risk(invoice({}), [
        {"type":"OTHER", "severity":"LOW", "description":"Review handwriting!", "field":"item"},
        {"type":"OTHER", "severity":"HIGH", "description":"Review handwriting", "field":"item"},
        {"type":"OTHER", "severity":"LOW", "description":"Check vendor name", "field":"vendor_name"}], "2026-11-30")
    assert len(result["ai_observations"]) == 2
    assert next(item for item in result["ai_observations"] if item["field"] == "item")["severity"] == "HIGH"


def test_independent_confirmed_findings_can_reach_high_without_double_counting_ai():
    data = invoice({"subtotal": {"raw": "100"}, "tax": {"raw": "18"}, "total": {"raw": "150"},
                    "cgst": {"raw": "10"}, "sgst": {"raw": "10"},
                    "vendor_gstin": {"raw": "27AAPFU0939F1Z0"}, **explicit_adjustments()})
    result = assess_risk(data, [], "2026-11-30")
    assert result["score"] >= 70 and result["level"] == "HIGH"


def test_legacy_api_record_is_readable_with_unavailable_coverage(monkeypatch):
    for key, value in {"AWS_ACCESS_KEY_ID": "testing", "AWS_SECRET_ACCESS_KEY": "testing",
                       "AWS_DEFAULT_REGION": "us-east-1", "AWS_EC2_METADATA_DISABLED": "true"}.items():
        monkeypatch.setenv(key, value)
    spec = importlib.util.spec_from_file_location("phase18_invoices_api", ROOT / "api" / "invoices.py")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    record = module._api_invoice({"status": "COMPLETED", "risk_score": 0, "risk_level": "LOW"})
    assert record["risk_assessment"]["coverage"] == "UNAVAILABLE"
    json.dumps(record)
