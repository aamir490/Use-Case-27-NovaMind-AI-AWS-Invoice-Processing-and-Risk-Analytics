"""Deterministic extraction-quality assessment, not payment approval or fraud risk.

Only fixed reason codes and bounded field identifiers are persisted. Missing evidence
never passes the check. Thresholds are policy defaults, not calibrated probabilities.
"""
MIN_BPS = 9000
MAX_ISSUES = 64
REQUIRED = ('invoice_number', 'vendor_name', 'receipt_date', 'total_amount')
OPTIONAL = ('due_date', 'subtotal', 'tax')
ROW_FIELDS = ('item', 'price', 'quantity')
ADV_SUMMARY = ('vendor_name','vendor_address','vendor_gstin','customer_name','customer_address',
               'customer_gstin','invoice_number','invoice_date','due_date','purchase_order_number',
               'payment_terms','subtotal','tax','total','amount_due','amount_paid','discount',
               'shipping','service_charge','prior_balance','tax_rate','rounding','cgst','sgst','igst','utgst','cess')
ADV_ROW = ('description','product_code','quantity','unit_price','line_total','discount','tax',
           'cgst','sgst','igst','utgst','cess','hsn_sac','unit_of_measure','bag_count',
           'net_weight','rate_basis','translated_item')


def _dict(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []


def _present(raw):
    return isinstance(raw, str) and bool(raw.strip())


def _score(value):
    return type(value) is int and 0 <= value <= 10000


def assess_quality(data):
    """Assess OCR evidence only; legacy or partial data must be reviewed."""
    data = _dict(data)
    issues = []
    issue_count = 0
    nova = data.get('ocr_provider') == 'bedrock_nova'

    def flag(code, field):
        nonlocal issue_count
        issue_count += 1
        if len(issues) < MAX_ISSUES:
            issues.append({'code': code, 'field': field})

    def check(raw, evidence, field, required=False):
        evidence = _dict(evidence)
        if evidence.get('conflict') is True:
            flag('CONFLICTING_VALUE', field)
            return
        if not _present(raw):
            if required:
                flag('MISSING_FIELD', field)
            return
        if nova:
            # Null confidence is expected, but missing/contradictory evidence is not.
            if evidence.get('conflict') is not False:
                flag('FIELD_EVIDENCE_UNAVAILABLE', field)
            elif any(evidence.get(k) is not None for k in ('value_bps', 'type_bps', 'label_bps')):
                flag('UNEXPECTED_NOVA_CONFIDENCE', field)
            return
        if evidence.get('conflict') is not False:
            flag('MISSING_CONFIDENCE', field)
            return
        for key, label in (('value_bps', 'VALUE'), ('type_bps', 'TYPE')):
            value = evidence.get(key)
            if not _score(value):
                flag('MISSING_' + label + '_CONFIDENCE', field)
            elif value < MIN_BPS:
                flag('LOW_' + label + '_CONFIDENCE', field)
        label = evidence.get('label_bps')
        if label is not None and (not _score(label) or label < MIN_BPS):
            flag('LOW_OR_INVALID_LABEL_CONFIDENCE', field)

    if nova:
        flag('NOVA_UNCALIBRATED_EXTRACTION', 'document')
    confidence = _dict(data.get('ocr_confidence'))
    if confidence.get('schema_version') != 1:
        flag('OCR_EVIDENCE_UNAVAILABLE', 'document')
    if type(confidence.get('expense_document_count')) is not int or confidence['expense_document_count'] != 1:
        flag('EXPENSE_DOCUMENT_COUNT_NOT_ONE', 'document')
    summary = _dict(confidence.get('summary'))
    for field in REQUIRED + OPTIONAL:
        check(data.get(field), summary.get(field), field, field in REQUIRED)
    rows = _list(data.get('line_items'))
    row_evidence = _list(confidence.get('line_items'))
    if not isinstance(data.get('line_items'), list) or len(rows) != len(row_evidence):
        flag('LINE_ITEM_EVIDENCE_MISMATCH', 'line_items')
    for index, row in enumerate(rows):
        evidence = _dict(row_evidence[index]) if index < len(row_evidence) else {}
        for field in ROW_FIELDS:
            check(_dict(row).get(field), evidence.get(field), f'line_items[{index}].{field}', field in ('item','price'))

    currency = _dict(data.get('currency_details'))
    if (currency.get('schema_version') != 1 or currency.get('status') != 'RESOLVED'
            or currency.get('code') not in ('INR', 'USD') or currency.get('code') != data.get('currency')):
        flag('CURRENCY_NOT_RESOLVED', 'currency')
    if currency.get('review_reasons') or not isinstance(currency.get('review_reasons'), list):
        flag('CURRENCY_REVIEW_FLAGS', 'currency')
    amounts = _dict(currency.get('summary_minor'))
    for field in ('total_amount','subtotal','tax'):
        if (field == 'total_amount' or _present(data.get(field))) and type(amounts.get(field)) is not int:
            flag('AMOUNT_NOT_NORMALIZED', field)
    prices = _list(currency.get('line_item_price_minor'))
    if len(prices) != len(rows) or not isinstance(currency.get('line_item_price_minor'), list):
        flag('LINE_ITEM_AMOUNT_MISMATCH', 'line_items')
    for index in range(len(rows)):
        if index >= len(prices) or type(prices[index]) is not int:
            flag('AMOUNT_NOT_NORMALIZED', f'line_items[{index}].price')

    advanced = _dict(data.get('advanced_details'))
    advanced_reasons = advanced.get('review_reasons')
    if (advanced.get('schema_version') != 1 or advanced.get('status') != 'EXTRACTED'
            or not isinstance(advanced_reasons, list)
            or any(reason != 'NOVA_UNCALIBRATED_EXTRACTION' or not nova for reason in advanced_reasons)):
        flag('ADVANCED_EVIDENCE_REVIEW', 'advanced_details')
    advanced_summary = _dict(advanced.get('summary'))
    advanced_rows = _list(advanced.get('line_items'))
    if not isinstance(advanced.get('summary'), dict) or not isinstance(advanced.get('line_items'), list):
        flag('ADVANCED_EVIDENCE_UNAVAILABLE', 'advanced_details')
    for field in ADV_SUMMARY:
        if field in advanced_summary:
            ev = _dict(advanced_summary[field])
            check(ev.get('raw'), ev, 'advanced_details.' + field, True)
    mapped = []
    for index, row in enumerate(advanced_rows):
        row = _dict(row)
        legacy = row.get('legacy_row_index')
        if type(legacy) is int and 0 <= legacy < len(rows):
            mapped.append(legacy)
        else:
            flag('ADVANCED_ROW_NOT_MAPPED', f'advanced_details.line_items[{index}]')
        fields = _dict(row.get('fields'))
        if not fields:
            flag('ADVANCED_ROW_EVIDENCE_MISSING', f'advanced_details.line_items[{index}]')
        for field in ADV_ROW:
            if field in fields:
                ev = _dict(fields[field])
                check(ev.get('raw'), ev, f'advanced_details.line_items[{index}].{field}', True)
    if mapped != list(range(len(rows))):
        flag('ADVANCED_ROW_MAPPING_MISMATCH', 'advanced_details.line_items')
    return {'schema_version': 1, 'status': 'REVIEW_REQUIRED' if issue_count else 'NO_FLAGS',
            'threshold_bps': MIN_BPS, 'issue_count': issue_count, 'issues': issues,
            'issues_truncated': issue_count > len(issues)}
