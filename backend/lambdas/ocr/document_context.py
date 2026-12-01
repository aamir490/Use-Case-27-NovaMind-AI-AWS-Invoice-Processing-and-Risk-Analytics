"""Conservative jurisdiction hints from explicit document evidence."""
import re


def document_context(summary, lines):
    address = str(summary.get("vendor_address") or "")
    safe_lines = [line for line in lines if isinstance(line, str)]
    joined = "\n".join(safe_lines)
    vat = {m.group(1) for line in safe_lines if (m := re.fullmatch(
        r"\s*(?:VAT|VAT\s+Reg(?:istration)?\.?)\s*(?:No\.?|Number|#)?\s*[:=.-]?\s*([0-9][0-9 -]{7,15}[0-9])\s*", line, re.I))}
    vat = {re.sub(r"[ -]", "", value) for value in vat if len(re.sub(r"[ -]", "", value)) == 9}
    miti = {m.group(1) for line in safe_lines if (m := re.fullmatch(
        r"\s*(?:Invoice\s+)?Miti\s*[:=.-]?\s*([0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{4})\s*", line, re.I))}
    context = {}
    summary_gstins = [str(summary.get(key) or "").upper() for key in ("vendor_gstin", "customer_gstin")]
    has_gstin = bool(re.search(r"\bGSTIN\b", joined, re.I) or any(
        re.fullmatch(r"[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9]Z[0-9A-Z]", value) for value in summary_gstins))
    vendor_line = any(re.search(r"\b(?:vendor|seller|supplier)\b.*\b(?:Kathmandu|Nepal)\b", line, re.I) for line in safe_lines)
    if ((re.search(r"\b(?:Kathmandu|Nepal)\b", address, re.I) or vendor_line)
            and not re.search(r"\bIndia\b", address, re.I) and len(vat) == 1 and not has_gstin):
        context.update(country_hint="NP", tax_registration_type="VAT", tax_registration_number=next(iter(vat)))
        if re.search(r"\bNPR\b|Nepal(?:ese)?\s+Rupees?", joined, re.I):
            context["currency_hint"] = "NPR"
    indian_vendor_line = any(re.search(r"\b(?:vendor|seller|supplier)\b.*\b(?:India|Bharat)\b", line, re.I) for line in safe_lines)
    us_vendor_line = any(re.search(r"\b(?:vendor|seller|supplier)\b.*\b(?:United States(?: of America)?|USA|U\.S\.A\.)\b", line, re.I) for line in safe_lines)
    if not context and (has_gstin or re.search(r"\b(?:India|Bharat)\b", address, re.I) or indian_vendor_line):
        context["country_hint"] = "IN"
    elif not context and (re.search(r"\b(?:United States(?: of America)?|USA|U\.S\.A\.)\b", address, re.I) or us_vendor_line):
        context["country_hint"] = "US"
    if len(miti) == 1:
        context["alternate_calendar_date"] = next(iter(miti))
        context["alternate_calendar"] = "BIKRAM_SAMBAT_INDICATED"
    return context
