"""Currency/GST reconciliation stays exact and evidence-bound."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../lambdas/risk_scoring"))

from reconciliation import gstin_status, reconcile_invoice
from rules import assess_risk


def _invoice(**summary):
    return {"currency_details": {"code": "INR", "status": "RESOLVED", "summary_minor": {
        "total_amount": 11800, "subtotal": 10000, "tax": 1800}},
        "advanced_details": {"summary": {
            "discount": {"raw": "INR 0"}, "shipping": {"raw": "INR 0"},
            "service_charge": {"raw": "INR 0"}, **summary}},
        "invoice_number": "INV-100", "receipt_date": "2026-11-29", "total_amount": "INR 118",
        "vendor_name": "Vendor", "line_items": []}


def test_reconciliation_uses_minor_units_and_never_assumes_missing_discount():
    result = reconcile_invoice(_invoice(), "2026-11-30")
    assert result["status"] == "RECONCILED"
    assert "TOTAL_ARITHMETIC" in result["check_coverage"]["completed"]
    assert result["amounts_minor"]["total"] == 11800
    missing_discount = _invoice()
    del missing_discount["advanced_details"]["summary"]["discount"]
    missing = reconcile_invoice(missing_discount, "2026-11-30")
    assert missing["status"] == "REVIEW_REQUIRED"
    assert "TOTAL_ARITHMETIC" in missing["check_coverage"]["insufficient"]
    assert "INCOMPLETE_ADJUSTMENT_EVIDENCE" in missing["review_reasons"]
    assert "discount" not in missing["amounts_minor"]
    assert "expected_total" not in missing["amounts_minor"]
    assert not missing["findings"]


def test_gstin_checksum_and_component_excess_are_signals_not_legal_conclusions():
    assert gstin_status("27AAPFU0939F1ZV") == "VALID_CHECKSUM"
    assert gstin_status("27AAPFU0939F1Z0") == "INVALID_CHECKSUM"
    result = reconcile_invoice(_invoice(cgst={"raw": "INR 1000"}, sgst={"raw": "INR 1000"},
                                        vendor_gstin={"raw": "27AAPFU0939F1ZV"}))
    assert result["gstin"]["vendor"] == "VALID_CHECKSUM"
    assert {finding["type"] for finding in result["findings"]} == {"GST_COMPONENT_MISMATCH"}


def test_ai_observations_are_deduplicated_and_separate_from_confirmed_findings():
    result = assess_risk(_invoice(), [
        {"type": "OTHER", "severity": "LOW", "description": "First", "field": None},
        {"type": "OTHER", "severity": "HIGH", "description": "Higher", "field": None},
    ])
    assert len(result["ai_observations"]) == 2
    assert {item["severity"] for item in result["ai_observations"]} == {"LOW", "HIGH"}
    assert all(item["source"] == "DETERMINISTIC" for item in result["confirmed_findings"])
    assert result["explanation"]["score"] == result["score"]


def test_mixed_currency_never_derives_or_scores_gst_component_sum():
    data = _invoice(cgst={"raw": "USD 10"}, sgst={"raw": "INR 9"})
    result = reconcile_invoice(data, "2026-11-30")
    assert "GST_COMPONENT_SUM" in result["check_coverage"]["insufficient"]
    assert "GST_COMPONENT_SUM" not in result["check_coverage"]["completed"]
    assert "tax_minor" not in result["derived_values"]
    assert not result["findings"]


def test_ambiguous_gst_components_are_not_combined():
    result = reconcile_invoice(_invoice(cgst={"raw": "9"}, sgst={"raw": "9"},
                                       utgst={"raw": "9"}), "2026-11-30")
    assert "GST_COMPONENT_SUM" in result["check_coverage"]["insufficient"]
    assert "tax_minor" not in result["derived_values"]
    assert not result["findings"]
