"""
Textract response parser — extracted from the original lambda_function.py.
Converts the raw AnalyzeExpense response into a clean structured dict.
"""
import re
from typing import List, Dict, Any, Tuple
from confidence import empty_confidence, field_evidence, SUMMARY_TYPES, ROW_TYPES
from currency_normalization import currency_details
from advanced_extraction import advanced_details
from document_context import document_context


def parse_expense_document(textract_response: dict) -> Tuple[dict, List[str]]:
    """
    Parse a Textract AnalyzeExpense response.

    Args:
        textract_response: Raw response from textract.analyze_expense()

    Returns:
        (invoice_data, text_lines)
        - invoice_data: structured dict with all extracted fields
        - text_lines: flat list of every LINE block text (used for AI prompt)
    """
    invoice_data: Dict[str, Any] = {
        "invoice_number": None,
        "invoice_id": None,
        "vendor_name": None,
        "due_date": None,
        "receipt_date": None,
        "total_amount": None,
        "subtotal": None,
        "tax": None,
        "currency": "UNKNOWN",
        "line_items": [],
    }

    documents = textract_response.get("ExpenseDocuments") or []
    invoice_data["advanced_details"] = advanced_details(documents)
    confidence = empty_confidence(len(documents))
    invoice_data["ocr_confidence"] = confidence
    if not documents:
        invoice_data["currency_details"] = currency_details(documents, invoice_data)
        return invoice_data, []

    expense_doc = documents[0]
    confidence["summary"] = field_evidence(expense_doc.get("SummaryFields", []), SUMMARY_TYPES)

    # ── Summary fields ──────────────────────────────────────────────────
    for field in expense_doc.get("SummaryFields", []):
        field_type = field.get("Type", {}).get("Text", "")
        value = field.get("ValueDetection", {}).get("Text", "")

        if field_type == "INVOICE_RECEIPT_ID":
            invoice_data["invoice_number"] = value
            invoice_data["invoice_id"] = value
        elif field_type == "DUE_DATE":
            invoice_data["due_date"] = value
        elif field_type == "INVOICE_RECEIPT_DATE":
            invoice_data["receipt_date"] = value
        elif field_type == "TOTAL":
            invoice_data["total_amount"] = value
        elif field_type == "SUBTOTAL":
            invoice_data["subtotal"] = value
        elif field_type == "TAX":
            invoice_data["tax"] = value
        elif field_type == "VENDOR_NAME":
            invoice_data["vendor_name"] = value

    # ── Line items ──────────────────────────────────────────────────────
    items: List[str] = []
    prices: List[str] = []
    quantities: List[str] = []

    for group in expense_doc.get("LineItemGroups", []):
        for line_item in group.get("LineItems", []):
            item_text = price_text = qty_text = None
            for expense_field in line_item.get("LineItemExpenseFields", []):
                ft = expense_field.get("Type", {}).get("Text", "")
                val = expense_field.get("ValueDetection", {}).get("Text", "")
                if ft == "ITEM":
                    item_text = val
                elif ft == "PRICE":
                    price_text = val
                elif ft == "QUANTITY":
                    qty_text = val
            if item_text or price_text:
                confidence["line_items"].append(field_evidence(line_item.get("LineItemExpenseFields", []), ROW_TYPES))
                invoice_data["line_items"].append({
                    "item": item_text or "",
                    "price": price_text or "",
                    "quantity": qty_text or "",
                })

    # ── Raw text lines (for AI prompt) ──────────────────────────────────
    text_lines: List[str] = []
    for block in expense_doc.get("Blocks", []):
        if block.get("BlockType") == "LINE":
            text = block.get("Text", "").strip()
            if text:
                text_lines.append(text)

    details = currency_details(documents, invoice_data, text_lines)
    invoice_data["currency"] = details["code"]
    invoice_data["currency_details"] = details
    context = document_context({key: (value or {}).get("raw") for key, value in invoice_data["advanced_details"].get("summary", {}).items()}, text_lines)
    if context:
        alternate = context.get("alternate_calendar_date")
        if alternate and invoice_data.get("due_date") == alternate and not any(
                re.fullmatch(r"\s*(?:Due Date|Payment Due Date)\s*[:=]?\s*" + re.escape(alternate) + r"\s*", line, re.I)
                for line in text_lines):
            invoice_data["due_date"] = None
        invoice_data["document_context"] = context
    return invoice_data, text_lines
