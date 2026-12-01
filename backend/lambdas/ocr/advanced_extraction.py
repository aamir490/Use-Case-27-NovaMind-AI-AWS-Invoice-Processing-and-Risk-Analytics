"""Additional invoice evidence; never infer party roles or tax component totals.
Legacy financial fields stay unchanged for compatibility. No risk/approval decision.
"""
import re
from confidence import field_evidence

SUMMARY = {
    "VENDOR_NAME": "vendor_name", "VENDOR_ADDRESS": "vendor_address",
    "VENDOR_GST_NUMBER": "vendor_gstin", "RECEIVER_NAME": "customer_name",
    "RECEIVER_ADDRESS": "customer_address", "RECEIVER_GST_NUMBER": "customer_gstin",
    "INVOICE_RECEIPT_ID": "invoice_number", "INVOICE_RECEIPT_DATE": "invoice_date",
    "DUE_DATE": "due_date", "PO_NUMBER": "purchase_order_number",
    "PAYMENT_TERMS": "payment_terms", "SUBTOTAL": "subtotal", "TAX": "tax",
    "TOTAL": "total", "AMOUNT_DUE": "amount_due", "AMOUNT_PAID": "amount_paid",
    "DISCOUNT": "discount", "SHIPPING_HANDLING_CHARGE": "shipping",
    "SERVICE_CHARGE": "service_charge", "PRIOR_BALANCE": "prior_balance",
}
ROW = {"ITEM": "description", "PRODUCT_CODE": "product_code", "QUANTITY": "quantity",
       "UNIT_PRICE": "unit_price", "PRICE": "line_total", "DISCOUNT": "discount", "TAX": "tax"}
# Only explicit labels; generic GSTIN, address, rate and amount are ambiguous.
COMMON_LABELS = {"cgst": "cgst", "cgst amount": "cgst", "sgst": "sgst", "sgst amount": "sgst",
                 "igst": "igst", "igst amount": "igst", "utgst": "utgst", "utgst amount": "utgst",
                 "cess amount": "cess", "discount amount": "discount", "tax rate": "tax_rate",
                 "gst rate": "tax_rate", "gst %": "tax_rate", "tax %": "tax_rate",
                 "rounding": "rounding", "round off": "rounding", "rounding adjustment": "rounding"}
SUMMARY_LABELS = {**COMMON_LABELS, "vendor gstin": "vendor_gstin", "supplier gstin": "vendor_gstin",
                  "seller gstin": "vendor_gstin", "customer gstin": "customer_gstin",
                  "buyer gstin": "customer_gstin", "receiver gstin": "customer_gstin"}
ROW_LABELS = {**COMMON_LABELS, "hsn": "hsn_sac", "sac": "hsn_sac", "hsn code": "hsn_sac",
              "sac code": "hsn_sac", "hsn/sac": "hsn_sac", "hsn/sac code": "hsn_sac",
              "uom": "unit_of_measure", "unit of measure": "unit_of_measure",
              "unit of measurement": "unit_of_measure", "bags": "bag_count", "bag count": "bag_count",
              "no. of bags": "bag_count", "net weight": "net_weight", "net wt": "net_weight",
              "weight": "net_weight", "rate basis": "rate_basis", "rate per": "rate_basis",
              "translated description": "translated_item"}
COMPONENTS = {"cgst", "sgst", "igst", "utgst", "cess"}


def _label(field):
    text = (field.get("LabelDetection") or {}).get("Text")
    return re.sub(r"\s+", " ", text.strip().rstrip(":").strip().lower()) if isinstance(text, str) else ""


def _extract(fields, types, labels):
    candidates = {}
    reasons = set()
    for field in fields:
        kind = (field.get("Type") or {}).get("Text")
        label = _label(field)
        key = types.get(kind)
        explicit = labels.get(label)
        # A recognized component label must not be presented as aggregate tax.
        if explicit in {"tax_rate", "bag_count", "net_weight", "unit_of_measure", "rate_basis", "rounding"}:
            key = explicit
        elif kind == "TAX" and explicit in COMPONENTS:
            key = explicit
            reasons.add("TAX_COMPONENT_CLASSIFIED_AS_TAX")
        elif kind in ("OTHER", "EXPENSE_ROW"):
            key = explicit if kind == "OTHER" else None
        elif kind == "PRODUCT_CODE" and explicit == "hsn_sac":
            key = explicit
        if not key:
            continue
        raw = (field.get("ValueDetection") or {}).get("Text")
        if not isinstance(raw, str) or not raw.strip():
            continue
        # Preserve evidence without storing the full Textract geometry or blocks.
        candidates.setdefault(key, []).append({**field, "Type": {**(field.get("Type") or {}), "Text": key}})
    values = {}
    for key, matches in candidates.items():
        raw_values = list(dict.fromkeys(m["ValueDetection"]["Text"] for m in matches))
        scores = field_evidence(matches, {key: key})[key]
        values[key] = {"raw": raw_values[0] if len(raw_values) == 1 else None, **scores}
        if len(raw_values) > 1:
            reasons.add("CONFLICTING_FIELD:" + key)
    return values, reasons


def advanced_details(documents):
    result = {"schema_version": 1, "status": "EXTRACTED", "summary": {}, "line_items": [], "review_reasons": []}
    if len(documents) != 1:
        result.update(status="REVIEW_REQUIRED", review_reasons=["EXPENSE_DOCUMENT_COUNT_NOT_ONE"])
        return result
    doc = documents[0]
    summary, reasons = _extract(doc.get("SummaryFields", []), SUMMARY, SUMMARY_LABELS)
    result["summary"] = summary
    legacy_index = 0
    for group_index, group in enumerate(doc.get("LineItemGroups", [])):
        for row_index, row in enumerate(group.get("LineItems", [])):
            fields = row.get("LineItemExpenseFields", [])
            values, row_reasons = _extract(fields, ROW, ROW_LABELS)
            # Match legacy parser's selection and row inclusion exactly.
            legacy = {}
            for field in fields:
                kind = (field.get("Type") or {}).get("Text")
                if kind in ("ITEM", "PRICE"):
                    legacy[kind] = (field.get("ValueDetection") or {}).get("Text")
            included = bool(legacy.get("ITEM") or legacy.get("PRICE"))
            result["line_items"].append({"group_index": group_index, "row_index": row_index,
                                        "legacy_row_index": legacy_index if included else None,
                                        "fields": values})
            if included:
                legacy_index += 1
            elif values:
                row_reasons.add("ROW_NOT_IN_LEGACY_ITEMS")
            reasons.update(row_reasons)
    if not summary and not any(row["fields"] for row in result["line_items"]):
        reasons.add("NO_ADVANCED_FIELD_EVIDENCE")
    result["review_reasons"] = sorted(reasons)
    if reasons:
        result["status"] = "REVIEW_REQUIRED"
    return result
