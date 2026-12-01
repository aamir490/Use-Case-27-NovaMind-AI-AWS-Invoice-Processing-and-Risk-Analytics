"""Conservative currency detection and lossless INR/USD minor units.

Raw invoice strings stay unchanged. No FX conversion or risk decision here.
"""
import re
from confidence import confidence_bps

SUPPORTED = {"INR", "USD"}
SUMMARY = {"TOTAL": "total_amount", "SUBTOTAL": "subtotal", "TAX": "tax"}
MONETARY = set(SUMMARY) | {"PRICE", "UNIT_PRICE", "AMOUNT_DUE", "DISCOUNT", "SHIPPING_HANDLING_CHARGE", "SERVICE_CHARGE", "AMOUNT_PAID", "PRIOR_BALANCE", "GRATUITY"}
MIN_PROVIDER_BPS = 9000
# Markers are anchored to money values. Do not infer currency from vendor text.
MARKER = r"(?:US\$|CA\$|C\$|AU\$|A\$|HK\$|NZ\$|R\$|[A-Za-z]{3}|Rs\.?|₹|\$|€|£|¥)"
MONEY = re.compile(rf"(?P<sign1>[+-])?\s*(?P<prefix>{MARKER})?\s*(?P<sign2>[+-])?\s*(?P<number>[0-9][0-9,.]*)\s*(?P<suffix>{MARKER})?", re.IGNORECASE)
WESTERN = re.compile(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?")
INDIAN = re.compile(r"[0-9]{1,2}(?:,[0-9]{2})+,[0-9]{3}(?:\.[0-9]{1,2})?")


def _split(raw):
    if not isinstance(raw, str) or len(raw) > 128:
        return None, False
    raw = raw.strip()
    raw = re.sub(r"\s*/-\s*$", "", raw)
    parens = raw.startswith("(") and raw.endswith(")")
    if parens:
        raw = raw[1:-1].strip()
    match = MONEY.fullmatch(raw)
    if not match or (match['sign1'] and match['sign2']) or (parens and (match['sign1'] or match['sign2'])):
        return None, False
    return match, parens or '-' in (match['sign1'], match['sign2'])


def _marker_code(marker):
    if not marker:
        return None
    marker = marker.upper().rstrip('.')
    return {"₹": "INR", "US$": "USD", "$": "DOLLAR_UNSPECIFIED", "RS": "RUPEE_UNSPECIFIED",
            "€": "EUR", "£": "GBP", "¥": "YEN_OR_YUAN", "CA$": "CAD", "C$": "CAD",
            "AU$": "AUD", "A$": "AUD", "HK$": "HKD", "NZ$": "NZD", "R$": "BRL"}.get(marker, marker)


def amount_minor(raw, code):
    """Exact signed integer cents/paise; reject ambiguous formats and rounding."""
    if code not in SUPPORTED:
        return None
    match, negative = _split(raw)
    if not match:
        return None
    allowed = {code, 'DOLLAR_UNSPECIFIED' if code == 'USD' else 'RUPEE_UNSPECIFIED'}
    if any(_marker_code(match[k]) not in allowed | {None} for k in ('prefix', 'suffix')):
        return None
    number = match['number']
    if not WESTERN.fullmatch(number) and not (code == 'INR' and INDIAN.fullmatch(number)):
        return None
    whole, _, fraction = number.replace(',', '').partition('.')
    if len(whole) > 12:
        return None
    minor = int(whole) * 100 + int(fraction.ljust(2, '0'))
    return -minor if negative else minor


def _money_fields(doc):
    yield from doc.get('SummaryFields', [])
    for group in doc.get('LineItemGroups', []):
        for row in group.get('LineItems', []):
            yield from row.get('LineItemExpenseFields', [])


def currency_details(documents, invoice, text_lines=None):
    observed, trusted, ambiguous, evidence_rows = set(), set(), set(), []
    for doc in documents:
        for field in _money_fields(doc):
            if field.get('Type', {}).get('Text') not in MONETARY:
                continue
            raw = field.get('ValueDetection', {}).get('Text')
            if not isinstance(raw, str) or not raw.strip():
                continue
            match, _ = _split(raw)
            if match:
                for key in ('prefix', 'suffix'):
                    code = _marker_code(match[key])
                    if code in ('DOLLAR_UNSPECIFIED', 'RUPEE_UNSPECIFIED', 'YEN_OR_YUAN'):
                        ambiguous.add(code)
                    elif code:
                        observed.add(code)
                        trusted.add(code)
                        evidence_rows.append({"source": "MONETARY_MARKER", "raw": raw, "code": code})
            evidence = field.get('Currency')
            if isinstance(evidence, dict):
                code = evidence.get('Code')
                if isinstance(code, str) and re.fullmatch(r'[A-Z]{3}', code):
                    observed.add(code)
                    score = confidence_bps(evidence.get('Confidence'))
                    if score is not None and score >= MIN_PROVIDER_BPS:
                        trusted.add(code)
                        evidence_rows.append({"source": "PROVIDER_CURRENCY", "raw": code, "code": code})
    for line in text_lines or []:
        if not isinstance(line, str) or len(line) > 1024:
            continue
        matches = []
        explicit = re.fullmatch(r"\s*(?:Currency|Currency Code)\s*[:=]?\s*(INR|USD|NPR|EUR|GBP)\s*", line, re.I)
        if explicit:
            matches.append(explicit.group(1).upper())
        if re.search(r"\bIndian Rupees?\b.*\bOnly\b", line, re.I):
            matches.append("INR")
        if (re.search(r"\bNepal(?:ese)? Rupees?\b.*\bOnly\b", line, re.I)
                or re.fullmatch(r"\s*(?:(?:amount|total) in words\s*[:=]?\s*)?NPR\s+[A-Za-z]+(?:[ -]+[A-Za-z]+)*\s+only\s*\.?\s*", line, re.I)):
            matches.append("NPR")
        if re.search(r"\b(?:US Dollars?|USD)\b.*\bOnly\b", line, re.I):
            matches.append("USD")
        for code in set(matches):
            observed.add(code); trusted.add(code)
            evidence_rows.append({"source": "DOCUMENT_TEXT", "raw": line, "code": code})
    reasons = []
    code = 'UNKNOWN'
    status = 'UNKNOWN'
    if len(documents) != 1:
        reasons.append('EXPENSE_DOCUMENT_COUNT_NOT_ONE')
    elif len(observed) > 1:
        status = 'CONFLICT'
    elif observed:
        candidate = next(iter(observed))
        if candidate not in SUPPORTED:
            status = 'UNSUPPORTED'
        elif ambiguous - ({'DOLLAR_UNSPECIFIED'} if candidate == 'USD' else {'RUPEE_UNSPECIFIED'}):
            status = 'CONFLICT'
        elif candidate not in trusted:
            status = 'LOW_CONFIDENCE'
        else:
            code, status = candidate, 'RESOLVED'
    if status != 'RESOLVED':
        reasons.append('CURRENCY_' + status)
    summary, prices = {}, []
    confidence = invoice['ocr_confidence']
    def normalize(raw, evidence):
        if evidence.get('conflict'):
            reasons.append('CONFLICTING_AMOUNT')
            return None
        result = amount_minor(raw, code)
        if code in SUPPORTED and raw not in (None, '') and result is None:
            reasons.append('INVALID_AMOUNT_FORMAT')
        return result
    for key in SUMMARY.values():
        summary[key] = normalize(invoice.get(key), confidence['summary'].get(key, {}))
    for row, evidence in zip(invoice['line_items'], confidence['line_items']):
        prices.append(normalize(row.get('price'), evidence.get('price', {})))
    return {'schema_version': 1, 'code': code, 'status': status,
            'observed_codes': sorted(observed), 'trusted_codes': sorted(trusted),
            'ambiguous_markers': sorted(ambiguous), 'review_reasons': sorted(set(reasons)),
            'evidence': evidence_rows[:32], 'summary_minor': summary, 'line_item_price_minor': prices}
