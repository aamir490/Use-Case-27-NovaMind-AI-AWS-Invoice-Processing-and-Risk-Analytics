"""Textract confidence evidence for fields selected by the legacy parser.

Scores are integer hundredths of a percent (0..10000), rounded down.
None means unknown, not zero. Conflicting candidate values are not trusted.
This module does not decide fraud risk or auto-approve an invoice.
"""
from decimal import Decimal, ROUND_FLOOR

SUMMARY_TYPES = {
    "INVOICE_RECEIPT_ID": "invoice_number", "VENDOR_NAME": "vendor_name",
    "DUE_DATE": "due_date", "INVOICE_RECEIPT_DATE": "receipt_date",
    "TOTAL": "total_amount", "SUBTOTAL": "subtotal", "TAX": "tax",
}
ROW_TYPES = {"ITEM": "item", "PRICE": "price", "QUANTITY": "quantity"}


def confidence_bps(value):
    if type(value) not in (int, float) or not 0 <= value <= 100:
        return None
    return int((Decimal(str(value)) * 100).to_integral_value(rounding=ROUND_FLOOR))


def _score(field, section):
    detection = field.get(section)
    if not isinstance(detection, dict):
        return None
    return confidence_bps(detection.get("Confidence"))


def field_evidence(fields, mapping):
    candidates = {key: [] for key in mapping.values()}
    for field in fields:
        key = mapping.get(field.get("Type", {}).get("Text"))
        if key is not None:
            candidates[key].append(field)
    evidence = {}
    for key, matches in candidates.items():
        values = [field.get("ValueDetection", {}).get("Text", "") for field in matches]
        nonempty = {v for v in values if isinstance(v, str) and v.strip()}
        conflict = len(nonempty) > 1
        # The legacy parser selects the last candidate. Never attribute a
        # previous non-empty detection to a blank selected value.
        selected = values[-1] if values else None
        scores = {"value_bps": None, "type_bps": None, "label_bps": None, "conflict": conflict}
        if isinstance(selected, str) and selected.strip() and not conflict:
            same = [field for field, value in zip(matches, values) if value == selected]
            for name, section in (("value_bps", "ValueDetection"), ("type_bps", "Type"), ("label_bps", "LabelDetection")):
                readings = [_score(field, section) for field in same]
                if readings and all(reading is not None for reading in readings):
                    scores[name] = min(readings)
        evidence[key] = scores
    return evidence


def empty_confidence(expense_count):
    return {"schema_version": 1, "expense_document_count": expense_count,
            "summary": field_evidence([], SUMMARY_TYPES), "line_items": []}
