"""
Risk Scoring Lambda — Step 3 of the invoice processing pipeline.

Combines deterministic business rules with AI anomaly output
to produce a numeric risk score (0–100) and a risk level (LOW/MEDIUM/HIGH).

No external AWS calls are made here — pure computation.

Environment variables (set by CDK):
  JOBS_TABLE - DynamoDB table for processing job status
"""
import os
import sys
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.db import update_job_status
from rules import assess_risk


def handler(event: dict, context) -> dict:
    """
    Input:  PipelinePayload with ocr_data and ai_result populated
    Output: same dict + risk_score + risk_level + enriched_anomalies
    """
    invoice_id = event["invoice_id"]
    tenant_id = event["tenant_id"]
    job_id = event["job_id"]
    ocr_data = event.get("ocr_data", {})
    ai_result = event.get("ai_result", {})

    print(f"[RiskScoring] Scoring invoice {invoice_id}")
    update_job_status(job_id, tenant_id, "PROCESSING", "RISK_SCORING", execution_id=event["execution_id"])

    ai_anomalies = ai_result.get("anomalies", [])
    start = time.time()

    assessment = assess_risk(ocr_data, ai_anomalies, event.get("created_at"))
    risk_score, risk_level = assessment["score"], assessment["level"]

    elapsed_ms = int((time.time() - start) * 1000)
    print(f"[RiskScoring] score={risk_score} level={risk_level} | {elapsed_ms}ms")

    return {
        **event,
        "risk_score": risk_score,
        "risk_level": risk_level,
        "all_anomalies": assessment["all_anomalies"],
        "confirmed_findings": assessment["confirmed_findings"],
        "ai_observations": assessment["ai_observations"],
        "financial_reconciliation": assessment["financial_reconciliation"],
        "risk_assessment": assessment["risk_assessment"],
        "risk_explanation": assessment["explanation"],
        "financial_summary": assessment["financial_summary"],
    }
