"""Exact evidence-bound reconciliation; no currency assignment or legal verification."""
import re
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

GSTIN_CHARS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9]Z[0-9A-Z]$")
NUMBER = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+|[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3})(?:\.[0-9]{1,4})?")


def _gstin_normalized(value):
    return re.sub(r"[\s-]", "", value.strip().upper()) if isinstance(value, str) else ""


def gstin_status(value, conflicting=False, applicable=True):
    if not applicable:
        return "NOT_APPLICABLE"
    if conflicting:
        return "CONFLICTING_EVIDENCE"
    value = _gstin_normalized(value)
    if not value:
        return "MISSING"
    if not GSTIN_PATTERN.fullmatch(value):
        return "INVALID_FORMAT"
    total, factor = 0, 1
    for char in value[:-1]:
        product = GSTIN_CHARS.index(char) * factor
        total += product // 36 + product % 36
        factor = 2 if factor == 1 else 1
    return "VALID_CHECKSUM" if value[-1] == GSTIN_CHARS[(36 - total % 36) % 36] else "INVALID_CHECKSUM"


def _decimal(raw, units=False):
    if not isinstance(raw, str) or not raw.strip() or "%" in raw or len(raw) > 128:
        return None
    value = raw.strip()
    negative = value.startswith("(") and value.endswith(")")
    if negative:
        value = value[1:-1].strip()
    value = re.sub(r"\s*/-\s*$", "", value)
    value = re.sub(r"^(?:INR|USD|NPR|Rs\.?|US\$|₹|\$)\s*", "", value, flags=re.I)
    value = re.sub(r"\s*(?:INR|USD|NPR)$", "", value, flags=re.I)
    if units:
        value = re.sub(r"\s*(?:kg|kgs?|kilograms?|bags?|pcs?|pieces?|units?)\s*$", "", value, flags=re.I)
    if value.startswith("-"):
        negative = True; value = value[1:].strip()
    if not NUMBER.fullmatch(value):
        return None
    try:
        number = Decimal(value.replace(",", ""))
    except InvalidOperation:
        return None
    return -number if negative else number


def _minor(raw):
    value = _decimal(raw)
    if value is None or value.as_tuple().exponent < -2 or abs(value) > Decimal("999999999999"):
        return None
    minor = value * 100
    return int(minor) if minor == minor.to_integral_value() else None


def _entry(invoice, key):
    return (((invoice.get("advanced_details") or {}).get("summary") or {}).get(key) or {})


def _raw(entry):
    return None if entry.get("conflict") else entry.get("raw")


def _summary_minor(invoice, key):
    normalized = ((invoice.get("currency_details") or {}).get("summary_minor") or {}).get(key)
    if type(normalized) is int:
        return normalized
    return _minor(_raw(_entry(invoice, "total" if key == "total_amount" else key)))


def _currency_marker(raw):
    if not isinstance(raw, str): return None
    if re.search(r"₹|\bINR\b", raw, re.I): return "INR"
    if re.search(r"US\$|\bUSD\b", raw, re.I): return "USD"
    if re.search(r"\bNPR\b", raw, re.I): return "NPR"
    return None


def _mixed_currency(invoice):
    codes = set()
    details = invoice.get("currency_details") or {}
    if details.get("status") == "CONFLICT":
        return True
    if details.get("status") == "RESOLVED" and details.get("code") in ("INR", "USD"):
        codes.add(details["code"])
    for key in ("total", "subtotal", "tax", "discount", "shipping", "service_charge", "rounding", "cgst", "sgst", "igst", "utgst", "cess"):
        code = _currency_marker(_raw(_entry(invoice, key)))
        if code: codes.add(code)
    for row in (invoice.get("advanced_details") or {}).get("line_items") or []:
        for entry in (row.get("fields") or {}).values():
            code = _currency_marker(_raw(entry or {}))
            if code: codes.add(code)
    return len(codes) > 1


def _parse_date(raw, country):
    formats = ["%Y-%m-%d"] + (["%d/%m/%Y", "%d-%m-%Y"] if country in ("IN", "NP") else ["%m/%d/%Y", "%m-%d-%Y"] if country == "US" else [])
    if not isinstance(raw, str): return None
    for fmt in formats:
        try: return datetime.strptime(raw.strip(), fmt).date()
        except ValueError: pass
    return None


def _finding(kind, severity, description, field):
    return {"type": kind, "severity": severity, "description": description, "field": field, "source": "DETERMINISTIC"}


def reconcile_invoice(invoice, reference_date=None):
    currency = (invoice.get("currency_details") or {}).get("code")
    country = (invoice.get("document_context") or {}).get("country_hint")
    coverage = {key: [] for key in ("applicable", "completed", "skipped", "insufficient")}
    result = {"schema_version": 3, "currency": currency if currency in ("INR", "USD") else "UNKNOWN",
              "status": "INSUFFICIENT_EVIDENCE", "findings": [], "discrepancies": [], "review_reasons": [],
              "amounts_minor": {}, "gst_components_minor": {}, "derived_values": {}, "line_checks": [],
              "date_checks": [], "check_coverage": coverage, "gstin": {"vendor": "MISSING", "customer": "MISSING"}}
    if (invoice.get("currency_details") or {}).get("status") != "RESOLVED": result["review_reasons"].append("CURRENCY_NOT_RESOLVED")
    mixed = _mixed_currency(invoice)
    if mixed:
        result["review_reasons"].append("MIXED_CURRENCY_EVIDENCE")

    total, subtotal, extracted_tax = (_summary_minor(invoice, key) for key in ("total_amount", "subtotal", "tax"))
    components, component_conflict = {}, False
    if country not in ("NP", "US"):
        for name in ("cgst", "sgst", "igst", "utgst", "cess"):
            entry = _entry(invoice, name)
            if entry.get("conflict"):
                component_conflict = True
            elif entry.get("raw") is not None:
                value = _minor(entry["raw"])
                if value is None:
                    component_conflict = True
                    result["review_reasons"].append("INVALID_GST_COMPONENT_" + name.upper())
                else: components[name] = value
    result["gst_components_minor"] = components
    tax = extracted_tax
    coverage["applicable"].append("GST_COMPONENT_SUM") if components or component_conflict else coverage["skipped"].append("GST_COMPONENT_SUM")
    sources = []
    if not component_conflict and not mixed:
        if "igst" in components and not any(k in components for k in ("cgst", "sgst", "utgst")): sources = ["igst"]
        elif "cgst" in components and (("sgst" in components) != ("utgst" in components)) and "igst" not in components: sources = ["cgst", "sgst" if "sgst" in components else "utgst"]
        if sources and "cess" in components: sources.append("cess")
    if sources:
        component_tax = sum(components[name] for name in sources)
        coverage["completed"].append("GST_COMPONENT_SUM")
        if tax is None:
            tax = component_tax
            result["derived_values"]["tax_minor"] = {"value": tax, "provenance": [f"advanced_details.summary.{name}" for name in sources]}
        elif abs(tax - component_tax) > 1:
            result["findings"].append(_finding("GST_COMPONENT_MISMATCH", "HIGH", "Complete GST components conflict with extracted aggregate tax.", "tax"))
    elif components or component_conflict:
        coverage["insufficient"].append("GST_COMPONENT_SUM")
        result["review_reasons"].append("GST_COMPONENTS_INCOMPLETE_OR_CONFLICTING")

    result["amounts_minor"] = {"total": total, "subtotal": subtotal, "tax_extracted": extracted_tax, "tax_effective": tax}
    coverage["applicable"].append("TOTAL_ARITHMETIC")
    adjustments, adjustments_complete = {}, True
    for name in ("discount", "shipping", "service_charge"):
        entry = _entry(invoice, name); raw = _raw(entry)
        if raw is None: adjustments_complete = False
        else:
            value = _minor(raw)
            if value is None: adjustments_complete = False; result["review_reasons"].append("INVALID_" + name.upper())
            else: adjustments[name] = value
    rounding_entry = _entry(invoice, "rounding")
    if rounding_entry.get("conflict"): adjustments_complete = False
    elif rounding_entry.get("raw") is not None:
        rounding = _minor(rounding_entry["raw"])
        if rounding is None: adjustments_complete = False; result["review_reasons"].append("INVALID_ROUNDING")
        else: adjustments["rounding"] = rounding
    result["amounts_minor"].update(adjustments)
    if mixed:
        coverage["insufficient"].append("TOTAL_ARITHMETIC")
    elif all(type(value) is int for value in (total, subtotal, tax)) and adjustments_complete:
        expected = subtotal - adjustments["discount"] + tax + adjustments["shipping"] + adjustments["service_charge"] + adjustments.get("rounding", 0)
        result["amounts_minor"]["expected_total"] = expected; coverage["completed"].append("TOTAL_ARITHMETIC")
        if abs(total - expected) > 1:
            result["findings"].append(_finding("TOTAL_RECONCILIATION_MISMATCH", "HIGH", "Explicit subtotal, tax and adjustments do not reconcile to extracted total.", "total_amount"))
    else:
        coverage["insufficient"].append("TOTAL_ARITHMETIC")
        reason = "MISSING_TOTAL_SUBTOTAL_OR_TAX" if not all(type(value) is int for value in (total, subtotal, tax)) else "INCOMPLETE_ADJUSTMENT_EVIDENCE"
        result["review_reasons"].append(reason)
        if all(type(value) is int for value in (total, subtotal, tax)):
            result["discrepancies"].append({"type":"UNEXPLAINED_TOTAL_DISCREPANCY","field":"total_amount","description":"Extracted amounts differ or cannot be confirmed because adjustment evidence is incomplete."})

    advanced_rows = (invoice.get("advanced_details") or {}).get("line_items") or []
    line_totals, all_line_totals, subtotal_comparable = [], bool(advanced_rows), bool(advanced_rows)
    for index, row in enumerate(advanced_rows):
        fields = row.get("fields") or {}
        raw = lambda key: _raw(fields.get(key) or {})
        check_name = f"LINE_ARITHMETIC:{index}"; coverage["applicable"].append(check_name)
        line_total = _minor(raw("line_total")); rate_raw = raw("unit_price"); basis = str(raw("rate_basis") or "")
        if raw("tax") is not None or re.search(r"(?:inclusive|including|exclusive|excluding|plus)\s+tax|tax\s+(?:inclusive|exclusive)", basis, re.I):
            subtotal_comparable = False
        rate_basis_from_value = bool(isinstance(rate_raw, str) and re.search(r"/\s*k(?:g|ilo)", rate_raw, re.I))
        rate = _minor(re.sub(r"\s*/\s*k(?:g|ilo)(?:grams?)?\s*$", "", rate_raw, flags=re.I)) if rate_basis_from_value else _minor(rate_raw)
        weight_basis = rate_basis_from_value or bool(re.search(r"(?:per|/)\s*k(?:g|ilo)", basis, re.I))
        quantity, weight = _decimal(raw("quantity"), True), _decimal(raw("net_weight"), True)
        ambiguous_basis = bool((fields.get("rate_basis") or {}).get("conflict")
                               or (weight is not None and quantity is not None and not weight_basis and not basis))
        factor = weight if weight_basis else quantity if not ambiguous_basis else None
        if line_total is not None: line_totals.append(line_total)
        else: all_line_totals = False
        if mixed or line_total is None or rate is None or factor is None:
            coverage["insufficient"].append(check_name)
            result["line_checks"].append({"row_index":row.get("row_index", index),"status":"INSUFFICIENT_EVIDENCE","rate_basis":raw("rate_basis")})
            continue
        expected_decimal = Decimal(rate) * factor
        if expected_decimal != expected_decimal.to_integral_value():
            coverage["insufficient"].append(check_name); continue
        expected = int(expected_decimal)
        discount, line_tax = _minor(raw("discount")), _minor(raw("tax"))
        if raw("discount") is not None and discount is None:
            coverage["insufficient"].append(check_name); continue
        expected -= discount or 0
        if line_tax is not None and re.search(r"(?:plus|exclusive|excluding)\s+tax|tax\s+exclusive", basis, re.I): expected += line_tax
        elif line_tax is not None and not re.search(r"(?:inclusive|including)\s+tax|tax\s+inclusive", basis, re.I):
            coverage["insufficient"].append(check_name); continue
        status = "MATCH" if abs(line_total - expected) <= 1 else "MISMATCH"
        coverage["completed"].append(check_name)
        result["line_checks"].append({"row_index":row.get("row_index", index),"status":status,"line_total_minor":line_total,"expected_minor":expected,"rate_basis":raw("rate_basis")})
        if status == "MISMATCH": result["findings"].append(_finding("LINE_ARITHMETIC_MISMATCH","HIGH","Line total conflicts with explicit quantity or weight pricing evidence.",f"line_items[{index}]"))

    coverage["applicable"].append("SUBTOTAL_FROM_LINES") if advanced_rows else coverage["skipped"].append("SUBTOTAL_FROM_LINES")
    if advanced_rows and not mixed and all_line_totals and subtotal_comparable and subtotal is not None:
        coverage["completed"].append("SUBTOTAL_FROM_LINES")
        if abs(sum(line_totals) - subtotal) > 1:
            result["discrepancies"].append({"type":"SUBTOTAL_LINE_DISCREPANCY","field":"subtotal","description":"Extracted line totals do not equal extracted subtotal."})
    elif advanced_rows:
        coverage["insufficient"].append("SUBTOTAL_FROM_LINES")

    applicable_gstin = country not in ("NP", "US")
    for party in ("vendor", "customer"):
        entry = _entry(invoice, party + "_gstin"); raw_value = entry.get("raw")
        check = f"GSTIN_{party.upper()}"
        if not applicable_gstin:
            result["gstin"][party] = "NOT_APPLICABLE"; coverage["skipped"].append(check); continue
        if raw_value is None and not entry.get("conflict"):
            result["gstin"][party] = "MISSING"; coverage["skipped"].append(check); continue
        coverage["applicable"].append(check)
        status = gstin_status(raw_value, bool(entry.get("conflict")), True); result["gstin"][party] = status
        if status in ("CONFLICTING_EVIDENCE", "INVALID_FORMAT"):
            coverage["insufficient"].append(check); result["review_reasons"].append(status + ":" + party.upper() + "_GSTIN")
        else:
            coverage["completed"].append(check)
            supported = invoice.get("ocr_provider") != "bedrock_nova" or (entry.get("value_bps") or 0) >= 9000
            if status == "INVALID_CHECKSUM" and supported:
                result["findings"].append(_finding("GSTIN_CHECKSUM_INVALID","MEDIUM","Extracted GSTIN fails checksum validation; registration was not verified.",party + "_gstin"))
            elif status == "INVALID_CHECKSUM":
                result["review_reasons"].append("UNCALIBRATED_GSTIN_CHECKSUM:" + party.upper())

    try: reference = date.fromisoformat(reference_date[:10]) if isinstance(reference_date, str) else None
    except ValueError: reference = None
    receipt, due = _parse_date(invoice.get("receipt_date"), country), _parse_date(invoice.get("due_date"), country)
    coverage["applicable"].append("DATE_REFERENCE")
    if receipt and reference:
        coverage["completed"].append("DATE_REFERENCE"); future = receipt > reference
        result["date_checks"].append({"field":"receipt_date","status":"FUTURE" if future else "VALID"})
        if future: result["findings"].append(_finding("FUTURE_INVOICE_DATE","MEDIUM","Invoice date is after the explicit processing reference date.","receipt_date"))
    else: coverage["insufficient"].append("DATE_REFERENCE")
    if due:
        coverage["applicable"].append("DATE_ORDER")
    else:
        coverage["skipped"].append("DATE_ORDER")
    if receipt and due:
        coverage["completed"].append("DATE_ORDER")
        if due < receipt: result["findings"].append(_finding("DATE_ORDER_MISMATCH","MEDIUM","Due date is earlier than invoice date.","due_date"))
    elif due: coverage["insufficient"].append("DATE_ORDER")

    if result["findings"] or result["discrepancies"] or result["review_reasons"]:
        result["status"] = "REVIEW_REQUIRED" if coverage["completed"] else "INSUFFICIENT_EVIDENCE"
    elif coverage["insufficient"]:
        result["status"] = "INSUFFICIENT_EVIDENCE"
    elif coverage["completed"]: result["status"] = "RECONCILED"
    return result
