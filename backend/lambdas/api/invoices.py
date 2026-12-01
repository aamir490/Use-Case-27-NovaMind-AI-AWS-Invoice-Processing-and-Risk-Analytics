"""
API Lambda — Invoice CRUD endpoints

GET  /invoices            → list invoices with filters and pagination
GET  /invoices/{id}       → get single invoice detail
GET  /invoices/{id}/status → get processing job status
DELETE /invoices/{id}     → delete invoice

Environment variables (set by CDK):
  INVOICES_TABLE - DynamoDB invoices table name
  JOBS_TABLE     - DynamoDB jobs table name
  UPLOADS_BUCKET - S3 bucket (for deleting the original file)
"""
import json
import os
import sys
import base64
from botocore.exceptions import ClientError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.db import (get_invoice, list_invoices, get_job, FAILURE_MESSAGES,
                       request_invoice_deletion, record_invoice_review)
from shared.response import (
    TenantIdentityError,
    success,
    not_found,
    bad_request,
    error,
    unauthorized,
    get_tenant_id,
)




def handler(event: dict, context) -> dict:
    try:
        tenant_id = get_tenant_id(event)
        method = event.get("httpMethod", "GET")
        path = event.get("path", "")
        path_params = event.get("pathParameters") or {}
        query_params = event.get("queryStringParameters") or {}

        invoice_id = path_params.get("id")

        # Review is a distinct authenticated POST; never fall through to CRUD.
        if invoice_id and path.endswith("/review"):
            if method != "POST":
                return error("Method not allowed", 405, event=event)
            return _review_invoice(tenant_id, invoice_id, event)

        # Route: GET /invoices/{id}/status
        if invoice_id and path.endswith("/status"):
            return _get_status(tenant_id, invoice_id, event)

        # Route: GET /invoices/{id}
        if invoice_id and method == "GET":
            return _get_invoice(tenant_id, invoice_id, event)

        # Route: DELETE /invoices/{id}
        if invoice_id and method == "DELETE":
            return _delete_invoice(tenant_id, invoice_id, event)

        # Route: GET /invoices
        if method == "GET":
            return _list_invoices(tenant_id, query_params, event)

        return bad_request("Unknown route", event=event)

    except TenantIdentityError:
        return unauthorized(event=event)
    except ValueError as e:
        return bad_request(str(e), event=event)
    except Exception as e:
        print(f"[Invoices] Unexpected error: {e}")
        return error("Internal server error", event=event)


def _api_invoice(item):
    """Expose legacy assessment coverage without rewriting historical records."""
    if not isinstance(item, dict) or "risk_assessment" in item or item.get("status") != "COMPLETED":
        return item
    return {**item, "risk_assessment": {"schema_version": 1, "status": "UNAVAILABLE", "coverage": "UNAVAILABLE"}}


def _get_invoice(tenant_id: str, invoice_id: str, event: dict) -> dict:
    item = get_invoice(tenant_id, invoice_id)
    if not item:
        return not_found("Invoice not found", event=event)
    return success(_api_invoice(item), event=event)


def _get_status(tenant_id: str, invoice_id: str, event: dict) -> dict:
    """Return the processing status of an invoice."""
    # First check DynamoDB invoices table
    item = get_invoice(tenant_id, invoice_id)
    if item:
        return success({
            "invoice_id": invoice_id,
            "status": item.get("status", "UNKNOWN"),
            "risk_score": item.get("risk_score"),
            "risk_level": item.get("risk_level"),
            "risk_assessment": item.get("risk_assessment") or {"schema_version": 1, "status": "UNAVAILABLE", "coverage": "UNAVAILABLE"},
            "processing_time_ms": item.get("processing_time_ms"),
        }, event=event)

    # If not in invoices table yet, check processing_jobs
    job = get_job(f"job_{invoice_id}", tenant_id)
    if job and job.get("status") not in ("DELETING", "DELETED"):
        return success({
            "invoice_id": invoice_id,
            "status": job.get("status", "PENDING"),
            "stage": job.get("stage"),
            "error_message": (FAILURE_MESSAGES.get(job.get("stage"), FAILURE_MESSAGES["WORKFLOW_FAILED"])
                              if job.get("status") == "FAILED" else None),
        }, event=event)

    return not_found("Invoice not found", event=event)


def _list_invoices(tenant_id: str, query_params: dict, event: dict) -> dict:
    status = query_params.get("status")
    risk_level = query_params.get("risk_level")
    limit = min(int(query_params.get("page_size", "20")), 100)

    # Decode cursor for DynamoDB pagination
    last_key = None
    cursor = query_params.get("cursor")
    if cursor:
        try:
            last_key = json.loads(base64.b64decode(cursor).decode())
        except Exception:
            return bad_request("Invalid pagination cursor", event=event)

    result = list_invoices(
        tenant_id=tenant_id,
        status=status,
        risk_level=risk_level,
        limit=limit,
        last_key=last_key,
    )

    # Encode next cursor
    next_cursor = None
    if result.get("last_key"):
        next_cursor = base64.b64encode(
            json.dumps(result["last_key"]).encode()
        ).decode()

    return success({
        "items": [_api_invoice(item) for item in result["items"]],
        "count": len(result["items"]),
        "next_cursor": next_cursor,
    }, event=event)


def _delete_invoice(tenant_id: str, invoice_id: str, event: dict) -> dict:
    job = get_job(f"job_{invoice_id}", tenant_id)
    if not job:
        # Do not disclose legacy or other-tenant records.
        return not_found("Invoice not found", event=event)
    if job.get("tenant_id") != tenant_id or job.get("invoice_id") != invoice_id:
        return not_found("Invoice not found", event=event)
    status = job.get("status")
    if status in ("DELETING", "DELETED"):
        return success({"deleted": status == "DELETED", "invoice_id": invoice_id,
                        "deletion_status": status}, 200 if status == "DELETED" else 202, event=event)
    if status not in ("COMPLETED", "FAILED"):
        return error("Invoice processing must finish before deletion", 409, event=event)
    item = get_invoice(tenant_id, invoice_id)
    try:
        request_invoice_deletion(job, item)
    except (ValueError, KeyError, TypeError):
        return error("Invoice deletion requires manual review", 409, event=event)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "TransactionCanceledException":
            raise
        current = get_job(f"job_{invoice_id}", tenant_id)
        if (current and current.get("tenant_id") == tenant_id and current.get("invoice_id") == invoice_id
                and current.get("status") in ("DELETING", "DELETED")):
            done = current["status"] == "DELETED"
            return success({"deleted": done, "invoice_id": invoice_id,
                            "deletion_status": current["status"]}, 200 if done else 202, event=event)
        return error("Invoice state changed. Please retry deletion.", 409, event=event)
    return success({"deleted": False, "invoice_id": invoice_id,
                    "deletion_status": "DELETING"}, 202, event=event)


def _review_invoice(tenant_id, invoice_id, event):
    """Record the owner's attestation, not a correction or payment approval."""
    body = event.get("body")
    if event.get("isBase64Encoded") or not isinstance(body, str) or len(body) > 2048:
        return bad_request("Invalid review request", event=event)
    try:
        request = json.loads(body)
    except (ValueError, RecursionError):
        return bad_request("Invalid review request", event=event)
    if (not isinstance(request, dict) or set(request) != {"decision", "processed_at"}
            or request["decision"] not in ("VERIFIED", "REJECTED")
            or not isinstance(request["processed_at"], str)
            or not 1 <= len(request["processed_at"]) <= 64):
        return bad_request("Invalid review request", event=event)
    decision, processed_at = request["decision"], request["processed_at"]

    def evaluate(item):
        if (not item or item.get("tenant_id") != tenant_id
                or item.get("invoice_id") != invoice_id):
            return not_found("Invoice not found", event=event)
        quality = item.get("quality_assessment")
        if (item.get("status") != "COMPLETED" or not item.get("execution_id")
                or item.get("processed_at") != processed_at
                or not isinstance(quality, dict) or quality.get("schema_version") != 1
                or quality.get("status") != "REVIEW_REQUIRED"):
            return error("Invoice is not eligible for this review. Refresh invoice details.", 409, event=event)
        if "human_review" in item:
            review = item["human_review"]
            if (isinstance(review, dict) and review.get("decision") == decision
                    and review.get("reviewer_sub") == tenant_id):
                return success(review, event=event)
            return error("A review decision is already recorded", 409, event=event)
        return None

    item = get_invoice(tenant_id, invoice_id)
    response = evaluate(item)
    if response is not None:
        return response
    try:
        review = record_invoice_review(tenant_id, invoice_id, item["execution_id"], processed_at, decision)
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ConditionalCheckFailedException":
            return error("Review could not be recorded", event=event)
        # Concurrent review/deletion: read live state and return only a matching replay.
        response = evaluate(get_invoice(tenant_id, invoice_id))
        return response if response is not None else error("Invoice state changed. Refresh invoice details.", 409, event=event)
    return success(review, 201, event=event)
