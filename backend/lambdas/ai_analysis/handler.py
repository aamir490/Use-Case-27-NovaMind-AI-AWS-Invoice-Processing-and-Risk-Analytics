"""
AI Analysis Lambda — Step 2 of the invoice processing pipeline.

Calls Amazon Bedrock (Nova Micro) with a structured prompt.
Returns a machine-readable JSON anomaly report.

Environment variables (set by CDK):
  BEDROCK_MODEL_ID  - Model ID (default: us.amazon.nova-micro-v1:0)
  JOBS_TABLE        - DynamoDB table for processing job status
"""
import json
import os
import sys
import time
from decimal import Decimal, InvalidOperation
import unicodedata
import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, BotoCoreError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.db import update_job_status
from shared.exceptions import AIAnalysisError
from prompt_builder import build_analysis_prompt, SYSTEM_INSTRUCTIONS, PromptEvidenceError

BEDROCK_MODEL_ID = os.environ.get("BEDROCK_MODEL_ID", "us.amazon.nova-micro-v1:0")
MAX_OUTPUT_TOKENS = 1500
MAX_ENVELOPE_BYTES = 64 * 1024
MIN_REMAINING_MS = 45000
ESTIMATED_INPUT_USD_PER_MILLION = Decimal(os.environ.get("ESTIMATED_INPUT_USD_PER_MILLION", "0"))
ESTIMATED_OUTPUT_USD_PER_MILLION = Decimal(os.environ.get("ESTIMATED_OUTPUT_USD_PER_MILLION", "0"))
_LAST_USAGE = (0, 0)

# One SDK attempt. Only explicit throttling is retried by Step Functions.
bedrock_runtime = boto3.client("bedrock-runtime", config=Config(
    connect_timeout=3, read_timeout=35,
    retries={"mode": "standard", "total_max_attempts": 1},
))


class AIThrottled(AIAnalysisError):
    """Retryable explicit provider throttling (not an ambiguous timeout)."""


def _log_usage(response_body):
    global _LAST_USAGE
    usage = response_body.get("usage")
    if isinstance(usage, dict):
        values = [usage.get(key) for key in ("inputTokens", "outputTokens", "totalTokens")]
        if all(type(value) is int and 0 <= value <= 1000000 for value in values) and values[0] + values[1] == values[2]:
            print(json.dumps(dict(event="bedrock_token_usage", input_tokens=values[0],
                                  output_tokens=values[1], total_tokens=values[2])))
            _LAST_USAGE = (values[0], values[1])
            return _LAST_USAGE
    print("[AI] Provider token usage unavailable or invalid")
    _LAST_USAGE = (0, 0)
    return _LAST_USAGE


def _emit_llmops(input_tokens=0, output_tokens=0, latency_ms=0, throttled=0, provider_failure=0, schema_failure=0):
    """Privacy-safe embedded metrics: never emit prompts or invoice evidence."""
    estimated = (Decimal(input_tokens) * ESTIMATED_INPUT_USD_PER_MILLION + Decimal(output_tokens) * ESTIMATED_OUTPUT_USD_PER_MILLION) / Decimal(1_000_000)
    names = [("LLMRequests", "Count"), ("LLMInputTokens", "Count"), ("LLMOutputTokens", "Count"), ("LLMInferenceLatencyMs", "Milliseconds"), ("LLMToolInvocations", "Count"), ("LLMThrottles", "Count"), ("LLMProviderFailures", "Count"), ("LLMSchemaValidationFailures", "Count"), ("LLMEstimatedCostUsd", "None")]
    print(json.dumps({"_aws": {"Timestamp": int(time.time() * 1000), "CloudWatchMetrics": [{"Namespace": "FinMindAI/LLMOps", "Dimensions": [[]], "Metrics": [{"Name": name, "Unit": unit} for name, unit in names]}]}, "component": "analysis", "model": BEDROCK_MODEL_ID, "LLMRequests": 1, "LLMInputTokens": input_tokens, "LLMOutputTokens": output_tokens, "LLMInferenceLatencyMs": latency_ms, "LLMToolInvocations": 0, "LLMThrottles": throttled, "LLMProviderFailures": provider_failure, "LLMSchemaValidationFailures": schema_failure, "LLMEstimatedCostUsd": float(estimated)}))


def _invoke_once(prompt: str) -> str:
    """Make one bounded inference call and accept only a complete text response."""
    body = json.dumps({
        "system": [{"text": SYSTEM_INSTRUCTIONS}],
        "inferenceConfig": {"maxTokens": MAX_OUTPUT_TOKENS, "temperature": 0.2, "topP": 0.9},
        "messages": [{"role": "user", "content": [{"text": prompt}]}],
    }, separators=(",", ":"))
    try:
        response = bedrock_runtime.invoke_model(modelId=BEDROCK_MODEL_ID, body=body,
                                                contentType="application/json", accept="application/json")
        stream = response["body"]
        try:
            raw = stream.read(MAX_ENVELOPE_BYTES + 1)
        finally:
            stream.close()
        if not isinstance(raw, bytes) or len(raw) > MAX_ENVELOPE_BYTES:
            raise ValueError("Response envelope size")
        result = json.loads(raw, object_pairs_hook=_unique_object, parse_constant=_reject_constant)
        if not isinstance(result, dict):
            raise ValueError("Response envelope")
        _log_usage(result)
        if result.get("stopReason") != "end_turn":
            raise ValueError("Incomplete response")
        message = result["output"]["message"]
        if message.get("role") != "assistant":
            raise ValueError("Response role")
        content = message["content"]
        if (not isinstance(content, list) or len(content) != 1 or not isinstance(content[0], dict)
                or set(content[0]) != {"text"} or not isinstance(content[0]["text"], str)):
            raise ValueError("Response content")
        return content[0]["text"]
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code")
        message = str(exc.response.get("Error", {}).get("Message", "")).lower()
        if code == "ThrottlingException" and not any(term in message for term in ("tokens per day", "daily", "per-day", "per day")):
            raise AIThrottled("Bedrock request throttled") from None
        raise AIAnalysisError("Bedrock request failed") from None
    except (BotoCoreError, OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise AIAnalysisError("Bedrock response unavailable or incomplete") from None


# Local response contract. Model output is untrusted, even when it is valid JSON.
MAX_RESPONSE_BYTES = 16 * 1024
MAX_ANOMALIES = 32
ANOMALY_TYPES = frozenset({"MATH_ERROR", "DATE_INCONSISTENCY", "UNUSUAL_PRICE",
    "NON_STANDARD_FORMAT", "TAX_IRREGULARITY", "DUPLICATE_ITEM", "MISSING_FIELD", "OTHER"})
SEVERITIES = frozenset({"LOW", "MEDIUM", "HIGH"})


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON key")
        result[key] = value
    return result


def _reject_constant(_):
    raise ValueError("Non-finite JSON number")


def _valid_text(value, limit):
    return (isinstance(value, str) and 0 < len(value) <= limit and bool(value.strip())
            and not any(unicodedata.category(c) in {"Cc", "Cs"} for c in value))


def _parse_json_response(raw_text: str) -> dict:
    """Fail closed on malformed, ambiguous or out-of-contract model output."""
    try:
        if not isinstance(raw_text, str) or len(raw_text) > MAX_RESPONSE_BYTES:
            raise ValueError("Response size or type")
        if len(raw_text.encode("utf-8")) > MAX_RESPONSE_BYTES:
            raise ValueError("Response size")
        result = json.loads(raw_text, object_pairs_hook=_unique_object,
                            parse_constant=_reject_constant, parse_float=Decimal)
        if not isinstance(result, dict) or set(result) != {"anomalies", "summary", "confidence"}:
            raise ValueError("Response fields")
        anomalies = result["anomalies"]
        if not isinstance(anomalies, list) or len(anomalies) > MAX_ANOMALIES:
            raise ValueError("Anomaly list")
        for anomaly in anomalies:
            if not isinstance(anomaly, dict) or set(anomaly) != {"type", "severity", "description", "field"}:
                raise ValueError("Anomaly fields")
            kind, severity = anomaly["type"], anomaly["severity"]
            if not isinstance(kind, str) or kind not in ANOMALY_TYPES:
                raise ValueError("Anomaly type")
            if not isinstance(severity, str) or severity not in SEVERITIES:
                raise ValueError("Anomaly severity")
            if not _valid_text(anomaly["description"], 100):
                raise ValueError("Anomaly description")
            if anomaly["field"] is not None and not _valid_text(anomaly["field"], 160):
                raise ValueError("Anomaly field")
        if not _valid_text(result["summary"], 1000):
            raise ValueError("Summary")
        confidence = result["confidence"]
        # bool is an int subclass; reject it and numeric strings explicitly.
        if type(confidence) not in (int, Decimal) or not 0 <= confidence <= 1:
            raise ValueError("Confidence")
        # Preserve the existing JSON-serializable downstream interface.
        result["confidence"] = float(confidence)
        return result
    except (ValueError, TypeError, RecursionError, InvalidOperation, OverflowError):
        # Do not expose invoice/model text in logs or Step Functions error details.
        raise AIAnalysisError("AI response failed schema validation") from None


def handler(event: dict, context) -> dict:
    """
    Input:  PipelinePayload with ocr_data populated
    Output: same dict + ai_result (anomalies, summary, confidence)
    """
    invoice_id = event["invoice_id"]
    tenant_id = event["tenant_id"]
    job_id = event["job_id"]
    ocr_data = event.get("ocr_data", {})

    print(f"[AI] Analyzing invoice {invoice_id}")
    update_job_status(job_id, tenant_id, "PROCESSING", "AI_ANALYSIS", execution_id=event["execution_id"])

    text_lines = ocr_data.get("text_lines", [])
    if not text_lines:
        print("[AI] Warning: No text lines from OCR. Using structured evidence only.")

    start = time.monotonic()
    telemetry_emitted = False
    response_received = False

    try:
        prompt = build_analysis_prompt(text_lines, ocr_data)
        if context is not None and context.get_remaining_time_in_millis() < MIN_REMAINING_MS:
            raise AIAnalysisError("Insufficient inference time remaining")
        raw_response = _invoke_once(prompt)
        response_received = True
        ai_result = _parse_json_response(raw_response)
        # These claims require deterministic evidence or an external baseline that
        # this model call does not have. Keep them out of downstream observations.
        unsupported = {"UNUSUAL_PRICE", "DUPLICATE_ITEM", "DATE_INCONSISTENCY", "TAX_IRREGULARITY", "MATH_ERROR"}
        optional_fields = {"due_date", "payment_terms", "purchase_order_number", "vendor_gstin",
                           "customer_gstin", "gstin", "customer", "receiver"}
        unsupported_claims = ("market price", "unusual price", "overpriced", "duplicate invoice",
                              "duplicate item", "future date", "missing date", "date is missing",
                              "tax law", "illegal tax", "invalid tax rate", "arithmetic error",
                              "math error", "total mismatch")
        ai_result["anomalies"] = [item for item in ai_result["anomalies"]
            if item["type"] not in unsupported
            and not any(claim in item["description"].lower() for claim in unsupported_claims)
            and not (
                item["type"] == "MISSING_FIELD"
                and (str(item.get("field") or "").strip().lower().replace(" ", "_") in optional_fields
                     or "date" in str(item.get("field") or "").lower()))]
        # The model summary may repeat claims removed above. It is retained only
        # as unavailable-for-display commentary; risk scoring creates the
        # authoritative deterministic financial narrative.
        ai_result["summary"] = ""
        ai_result["analysis_status"] = "AVAILABLE"
    except AIThrottled:
        _emit_llmops(int(len(prompt) / 4), 0, int((time.monotonic() - start) * 1000), throttled=1)
        raise
    except (AIAnalysisError, PromptEvidenceError) as exc:
        print(f"[AI] Analysis failed: {type(exc).__name__}")
        schema_failure = int(isinstance(exc, AIAnalysisError) and str(exc) == "AI response failed schema validation")
        provider_failure = int(isinstance(exc, AIAnalysisError) and not schema_failure)
        _emit_llmops(int(len(prompt) / 4) if 'prompt' in locals() else 0, 0, int((time.monotonic() - start) * 1000), provider_failure=provider_failure, schema_failure=schema_failure)
        telemetry_emitted = True
        # Only a rejected optional commentary response may degrade safely.
        # Input boundaries, deadlines, provider errors and absent core OCR
        # evidence must still fail closed. Never persist rejected model text.
        evidence = ocr_data.get("ocr_confidence") or {}
        core_present = all(isinstance(ocr_data.get(key), str) and ocr_data[key].strip()
                           for key in ("invoice_number", "vendor_name", "total_amount"))
        single_document = (isinstance(evidence, dict)
                           and type(evidence.get("expense_document_count")) is int
                           and evidence["expense_document_count"] == 1)
        if not (response_received and schema_failure and core_present and single_document):
            raise AIAnalysisError("AI analysis failed") from None
        ai_result = {"anomalies": [], "summary": "", "confidence": 0.0,
                     "analysis_status": "UNAVAILABLE"}

    elapsed_ms = int((time.monotonic() - start) * 1000)
    if not telemetry_emitted:
        _emit_llmops(*_LAST_USAGE, elapsed_ms)
    print(f"[AI] Completed in {elapsed_ms}ms | anomalies found: {len(ai_result.get('anomalies', []))}")

    return {
        **event,
        "ai_result": {
            **ai_result,
            "ai_time_ms": elapsed_ms,
        },
    }
