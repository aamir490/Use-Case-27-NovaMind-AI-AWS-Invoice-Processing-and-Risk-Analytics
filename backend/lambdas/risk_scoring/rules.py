"""Deterministic risk scoring with explicit assessment coverage."""
import re
from reconciliation import reconcile_invoice


def check_math_error(invoice_data):
    reconciliation = reconcile_invoice(invoice_data)
    finding = next((item for item in reconciliation["findings"] if item["type"] == "TOTAL_RECONCILIATION_MISMATCH"), None)
    return bool(finding), finding["description"] if finding else ""


def check_missing_fields(invoice_data):
    return [field for field in ("invoice_number", "receipt_date", "total_amount", "vendor_name") if not invoice_data.get(field)]


def check_non_standard_invoice_number(invoice_data):
    value = invoice_data.get("invoice_number") or ""
    return value.isdigit() and len(value) < 3


def check_duplicate_line_items(invoice_data):
    """Compatibility helper only; duplicate descriptions are never a confirmed finding."""
    items = [item.get("item", "").strip().lower() for item in invoice_data.get("line_items", [])]
    return bool(items) and len(items) != len(set(items))


def _observations(anomalies):
    weights = {"HIGH": 3, "MEDIUM": 2, "LOW": 1}
    selected = {}
    for item in anomalies if isinstance(anomalies, list) else []:
        if not isinstance(item, dict) or item.get("severity") not in weights or not isinstance(item.get("type"), str):
            continue
        description = item.get("description") or "AI observation requires review."
        field = item.get("field") if isinstance(item.get("field"), str) else None
        semantic = re.sub(r"[^a-z0-9]+", " ", description.lower()).strip()
        key = (semantic, (field or "").lower())
        candidate = {"type": key[0], "severity": item["severity"], "description": item.get("description") or "AI observation requires review.",
                     "field": field, "source": "AI_OBSERVATION"}
        candidate["type"] = item["type"]
        if key not in selected or weights[candidate["severity"]] > weights[selected[key]["severity"]]:
            selected[key] = candidate
    return [selected[key] for key in sorted(selected, key=lambda item: (item[0], item[1] or ""))]


def assess_risk(invoice_data, ai_anomalies, reference_date=None):
    reconciliation = reconcile_invoice(invoice_data, reference_date)
    confirmed = list(reconciliation["findings"])
    observations = [item for item in _observations(ai_anomalies)
                    if (item["type"], item.get("field")) not in {(x["type"], x.get("field")) for x in confirmed}]
    points_by_type = {"TOTAL_RECONCILIATION_MISMATCH": 40, "GST_COMPONENT_MISMATCH": 25,
                      "GST_COMPONENT_EXCEEDS_TAX": 25, "LINE_ARITHMETIC_MISMATCH": 25,
                      "GSTIN_CHECKSUM_INVALID": 15, "FUTURE_INVOICE_DATE": 15, "DATE_ORDER_MISMATCH": 15}
    components = [{"source": item["source"], "type": item["type"], "field": item.get("field"),
                   "points": points_by_type.get(item["type"], 0)} for item in confirmed]
    components += [{"source": "AI_OBSERVATION", "type": item["type"], "field": item.get("field"), "points": 0}
                   for item in observations]
    score = min(100, sum(item["points"] for item in components))
    check_coverage = reconciliation.get("check_coverage") or {}
    applicable, completed = set(check_coverage.get("applicable") or []), set(check_coverage.get("completed") or [])
    insufficient, skipped = set(check_coverage.get("insufficient") or []), set(check_coverage.get("skipped") or [])
    coverage = "COMPLETE" if applicable and applicable <= completed and not insufficient else "PARTIAL" if completed else "UNASSESSED"
    status = "ASSESSED" if confirmed or (completed and not insufficient) else "INSUFFICIENT_EVIDENCE"
    level = ("HIGH" if score >= 70 else "MEDIUM" if score >= 30 else "LOW") if status == "ASSESSED" else None
    assessment = {"schema_version": 2, "status": status, "coverage": coverage, "reference_date": reference_date,
                  "applicable_checks": sorted(applicable), "completed_checks": sorted(completed),
                  "skipped_checks": sorted(skipped), "insufficient_evidence_checks": sorted(insufficient)}
    if confirmed:
        summary = f"Deterministic validation confirmed {len(confirmed)} finding(s); assessment coverage is {coverage.lower()}. Extracted amounts are not payment approval."
    elif reconciliation.get("discrepancies"):
        summary = f"Deterministic validation found {len(reconciliation['discrepancies'])} unexplained discrepancy requiring review; coverage is {coverage.lower()}."
    elif status != "ASSESSED":
        summary = "Deterministic risk assessment is incomplete because required evidence is unavailable or conflicting. No low-risk conclusion was assigned."
    else:
        summary = f"No confirmed deterministic risk findings were identified within {coverage.lower()} assessment coverage. Extracted amounts are not approved payable amounts."
    return {"score": score, "level": level, "risk_assessment": assessment,
            "confirmed_findings": confirmed, "ai_observations": observations,
            "all_anomalies": confirmed + observations, "financial_reconciliation": reconciliation,
            "financial_summary": summary,
            "explanation": {"schema_version": 2, "method": "confirmed-evidence-v3", "score": score,
                            "assessment": assessment, "components": components}}


def calculate_risk_score(invoice_data, ai_anomalies):
    result = assess_risk(invoice_data, ai_anomalies)
    return result["score"], result["level"]
