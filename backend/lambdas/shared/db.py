"""
DynamoDB client and helper functions shared across Lambda functions.
"""
import os
import boto3
from boto3.dynamodb.conditions import Key, Attr
from botocore.exceptions import ClientError
from typing import Optional, List, Dict, Any
import json
import re
from datetime import datetime, timezone
from boto3.dynamodb.types import TypeSerializer

# Table names come from environment variables set by CDK
INVOICES_TABLE = os.environ.get("INVOICES_TABLE", "invoices")
JOBS_TABLE = os.environ.get("JOBS_TABLE", "processing_jobs")

dynamodb = boto3.resource("dynamodb")
invoices_table = dynamodb.Table(INVOICES_TABLE)
jobs_table = dynamodb.Table(JOBS_TABLE)


def put_invoice(item: dict) -> bool:
    """Insert an invoice without replacing an existing record."""
    try:
        invoices_table.put_item(Item=item, ConditionExpression="attribute_not_exists(invoice_id)")
        print(f"[DB] Saved invoice {item.get('invoice_id')} for tenant {item.get('tenant_id')}")
        return True
    except ClientError as e:
        print(f"[DB] Error saving invoice: {e.response['Error']['Message']}")
        raise


def get_invoice(tenant_id: str, invoice_id: str) -> Optional[dict]:
    """Fetch a single invoice by composite key."""
    try:
        response = invoices_table.get_item(
            Key={"tenant_id": tenant_id, "invoice_id": invoice_id}, ConsistentRead=True
        )
        return response.get("Item")
    except ClientError as e:
        print(f"[DB] Error fetching invoice: {e.response['Error']['Message']}")
        raise


def list_invoices(
    tenant_id: str,
    status: Optional[str] = None,
    risk_level: Optional[str] = None,
    limit: int = 20,
    last_key: Optional[dict] = None,
) -> dict:
    """
    List invoices for a tenant with optional filters.
    Returns {'items': [...], 'last_key': ...}
    """
    kwargs: Dict[str, Any] = {
        "KeyConditionExpression": Key("tenant_id").eq(tenant_id),
        "Limit": limit,
        "ScanIndexForward": False,  # newest first
    }

    filter_parts = []
    if status:
        filter_parts.append(Attr("status").eq(status))
    if risk_level:
        filter_parts.append(Attr("risk_level").eq(risk_level))

    if filter_parts:
        combined = filter_parts[0]
        for part in filter_parts[1:]:
            combined = combined & part
        kwargs["FilterExpression"] = combined

    if last_key:
        kwargs["ExclusiveStartKey"] = last_key

    try:
        response = invoices_table.query(**kwargs)
        return {
            "items": response.get("Items", []),
            "last_key": response.get("LastEvaluatedKey"),
        }
    except ClientError as e:
        print(f"[DB] Error listing invoices: {e.response['Error']['Message']}")
        raise


def delete_invoice(tenant_id: str, invoice_id: str) -> bool:
    """Delete an invoice record."""
    try:
        invoices_table.delete_item(
            Key={"tenant_id": tenant_id, "invoice_id": invoice_id}
        )
        return True
    except ClientError as e:
        print(f"[DB] Error deleting invoice: {e.response['Error']['Message']}")
        raise


# ── Processing Jobs ───────────────────────────────────────────────

def create_job(job_id: str, invoice_id: str, tenant_id: str, s3_key: str) -> bool:
    """Create a new processing job record without replacing an existing job."""
    try:
        now = utc_now()
        jobs_table.put_item(
            Item={
                "job_id": job_id,
                "invoice_id": invoice_id,
                "tenant_id": tenant_id,
                "s3_key": s3_key,
                "status": "PENDING",
                "stage": "PENDING",
                "started_at": now,
                "updated_at": now,
            },
            ConditionExpression="attribute_not_exists(job_id)",
        )
        return True
    except ClientError as e:
        print(f"[DB] Error creating job: {e.response['Error']['Message']}")
        raise


def update_job_status(
    job_id: str,
    tenant_id: str,
    status: str,
    stage: str,
    *,
    execution_id: str,
) -> bool:
    """Advance only the owning, active execution; same-stage retries are allowed."""
    previous = {"OCR": "STARTING", "AI_ANALYSIS": "OCR",
                "RISK_SCORING": "AI_ANALYSIS", "STORING": "RISK_SCORING"}.get(stage)
    if status != "PROCESSING" or previous is None or not execution_id:
        raise ValueError("Invalid processing transition")
    jobs_table.update_item(
        Key={"job_id": job_id},
        UpdateExpression="SET #stage = :stage, updated_at = :now",
        ConditionExpression=(
            "attribute_exists(job_id) AND tenant_id = :tenant AND execution_id = :execution "
            "AND #status = :active AND (#stage = :previous OR #stage = :stage)"
        ),
        ExpressionAttributeNames={"#status": "status", "#stage": "stage"},
        ExpressionAttributeValues={":tenant": tenant_id, ":execution": execution_id,
                                   ":active": "PROCESSING", ":previous": previous,
                                   ":stage": stage, ":now": utc_now()},
    )
    return True


def get_job(job_id: str, tenant_id: Optional[str] = None) -> Optional[dict]:
    """Fetch a job, returning nothing when it is not owned by ``tenant_id``."""
    try:
        response = jobs_table.get_item(Key={"job_id": job_id}, ConsistentRead=True)
        item = response.get("Item")
        if tenant_id is not None and (
            not item or item.get("tenant_id") != tenant_id
        ):
            return None
        return item
    except ClientError as e:
        print(f"[DB] Error fetching job: {e.response['Error']['Message']}")
        raise


def utc_now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _conditional_failed(exc):
    return exc.response.get("Error", {}).get("Code") == "ConditionalCheckFailedException"


def claim_processing_job(job_id, tenant_id, invoice_id, key, version_id, execution_id, workflow_input):
    """Exactly one validated upload version may claim a pending job."""
    try:
        jobs_table.update_item(
            Key={"job_id": job_id},
            UpdateExpression="SET #s = :active, stage = :stage, execution_id = :execution, object_version = :version, workflow_input = :input, claimed_at = :now, updated_at = :now",
            ConditionExpression="tenant_id = :tenant AND invoice_id = :invoice AND s3_key = :key AND #s = :pending AND attribute_not_exists(execution_id)",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":tenant": tenant_id, ":invoice": invoice_id, ":key": key, ":pending": "PENDING", ":active": "PROCESSING", ":stage": "STARTING", ":execution": execution_id, ":version": version_id, ":input": workflow_input, ":now": utc_now()},
        )
        return True
    except ClientError as exc:
        if _conditional_failed(exc):
            return False
        raise


def reject_pending_upload(job_id, tenant_id, key):
    """Do not let an invalid or delayed event clobber an accepted job."""
    try:
        jobs_table.update_item(
            Key={"job_id": job_id},
            UpdateExpression="SET #s = :failed, stage = :stage, error_message = :error, updated_at = :now",
            ConditionExpression="tenant_id = :tenant AND s3_key = :key AND #s = :pending AND attribute_not_exists(execution_id)",
            ExpressionAttributeNames={"#s": "status"},
            ExpressionAttributeValues={":tenant": tenant_id, ":key": key, ":pending": "PENDING", ":failed": "FAILED", ":stage": "VALIDATION", ":error": "Upload validation failed", ":now": utc_now()},
        )
    except ClientError as exc:
        if not _conditional_failed(exc):
            raise


def complete_processing_job(item, job_id, execution_id):
    """Atomically insert the invoice and complete only its owning active job."""
    serializer = TypeSerializer()
    encode = lambda data: {k: serializer.serialize(v) for k, v in data.items()}
    tenant_id = item["tenant_id"]
    invoice_id = item["invoice_id"]
    if item.get("execution_id") != execution_id or item.get("job_id") != job_id:
        raise ValueError("Invoice execution ownership mismatch")
    try:
        boto3.client("dynamodb").transact_write_items(TransactItems=[
            {"Put": {"TableName": INVOICES_TABLE, "Item": encode(item),
                     "ConditionExpression": "attribute_not_exists(invoice_id)"}},
            {"Update": {"TableName": JOBS_TABLE, "Key": encode({"job_id": job_id}),
                        "UpdateExpression": "SET #s = :completed, stage = :done, updated_at = :now REMOVE workflow_input",
                        "ConditionExpression": "tenant_id = :tenant AND invoice_id = :invoice AND execution_id = :execution AND #s = :active AND #stage = :storing",
                        "ExpressionAttributeNames": {"#s": "status", "#stage": "stage"},
                        "ExpressionAttributeValues": encode({":tenant": tenant_id, ":invoice": invoice_id, ":execution": execution_id, ":active": "PROCESSING", ":completed": "COMPLETED", ":done": "DONE", ":storing": "STORING", ":now": utc_now()})}},
        ])
        return True
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") == "TransactionCanceledException":
            existing = get_invoice(tenant_id, invoice_id)
            job = get_job(job_id, tenant_id)
            if existing and job and existing.get("execution_id") == execution_id and job.get("execution_id") == execution_id and job.get("status") == "COMPLETED":
                return False
        raise


FAILURE_MESSAGES = {
    "VALIDATION": "Upload validation failed",
    "UPLOAD_EXPIRED": "Upload was not processed before its deadline. Please upload again.",
    "WORKFLOW_FAILED": "Invoice processing failed. Please upload again or contact support.",
    "WORKFLOW_TIMED_OUT": "Invoice processing timed out. Please upload again.",
    "WORKFLOW_ABORTED": "Invoice processing was stopped. Please upload again.",
    "START_EXPIRED": "Invoice processing could not start. Please upload again.",
    "RESULT_MISSING": "Invoice processing did not save a result. Please contact support.",
}


def fail_stale_job(job, stage):
    """Compare-and-set a snapshot; never overwrite a newer stage or terminal job."""
    if job["status"] not in ("PENDING", "PROCESSING") or stage not in FAILURE_MESSAGES:
        raise ValueError("Invalid stale-job transition")
    values = {":tenant": job["tenant_id"], ":invoice": job["invoice_id"],
              ":old": job["status"], ":updated": job["updated_at"],
              ":stage": stage, ":failed": "FAILED", ":now": utc_now(),
              ":error": FAILURE_MESSAGES[stage]}
    condition = ("tenant_id = :tenant AND invoice_id = :invoice AND #s = :old "
                 "AND updated_at = :updated")
    if job.get("execution_id"):
        condition += " AND execution_id = :execution"
        values[":execution"] = job["execution_id"]
    else:
        condition += " AND attribute_not_exists(execution_id)"
    try:
        jobs_table.update_item(
            Key={"job_id": job["job_id"]},
            ConditionExpression=condition,
            UpdateExpression=("SET #s = :failed, #stage = :stage, updated_at = :now, "
                              "error_message = :error REMOVE workflow_input"),
            ExpressionAttributeNames={"#s": "status", "#stage": "stage"},
            ExpressionAttributeValues=values,
        )
        return True
    except ClientError as exc:
        if _conditional_failed(exc):
            return False
        raise


# Deletion retains a small tenant-owned tombstone until the replay window expires.
DELETION_RETENTION_DAYS = 30
DELETION_GRACE_MINUTES = 30


def deletion_keys(job):
    tenant, invoice = job["tenant_id"], job["invoice_id"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", tenant) or not re.fullmatch(r"inv_[0-9]{8}_[0-9a-f]{8}", invoice):
        raise ValueError("Invalid deletion identity")
    if job["job_id"] != f"job_{invoice}":
        raise ValueError("Invalid deletion job")
    key = job["s3_key"]
    if key not in {f"invoices/{tenant}/{invoice}{ext}" for ext in (".png", ".jpg", ".pdf", ".tiff")}:
        raise ValueError("Invalid deletion key")
    return key, f"processed-text/{tenant}/{invoice}.txt"


def request_invoice_deletion(job, item):
    """Remove the live invoice and fence the job in the same transaction."""
    original, processed = deletion_keys(job)
    status = job["status"]
    if status not in ("COMPLETED", "FAILED"):
        raise ValueError("Job is not terminal")
    if status == "COMPLETED":
        if (not item or not job.get("execution_id") or
                any(item.get(k) != job.get(k) for k in
                    ("tenant_id", "invoice_id", "job_id", "execution_id", "s3_key")) or
                item.get("status") != "COMPLETED" or
                item.get("processed_text_s3_key") not in (None, "", processed)):
            raise ValueError("Invoice ownership cannot be verified")
    elif item is not None:
        raise ValueError("Unexpected invoice for failed job")
    encode = lambda data: {k: TypeSerializer().serialize(v) for k, v in data.items()}
    values = {":tenant": job["tenant_id"], ":invoice": job["invoice_id"],
              ":key": original, ":old": status, ":oldtime": job["updated_at"],
              ":deleting": "DELETING", ":stage": "DELETION_PENDING", ":now": utc_now()}
    condition = ("tenant_id = :tenant AND invoice_id = :invoice AND s3_key = :key "
                 "AND #s = :old AND updated_at = :oldtime")
    if job.get("execution_id"):
        condition += " AND execution_id = :execution"
        values[":execution"] = job["execution_id"]
    else:
        condition += " AND attribute_not_exists(execution_id)"
    delete = {"TableName": INVOICES_TABLE,
              "Key": encode({"tenant_id": job["tenant_id"], "invoice_id": job["invoice_id"]})}
    if item is None:
        delete["ConditionExpression"] = "attribute_not_exists(invoice_id)"
    else:
        delete.update(ConditionExpression="job_id = :job AND execution_id = :execution AND s3_key = :key AND #s = :completed",
                      ExpressionAttributeNames={"#s": "status"},
                      ExpressionAttributeValues=encode({":job": job["job_id"], ":execution": job["execution_id"],
                                                       ":key": original, ":completed": "COMPLETED"}))
    boto3.client("dynamodb").transact_write_items(TransactItems=[
        {"Update": {"TableName": JOBS_TABLE, "Key": encode({"job_id": job["job_id"]}),
                    "ConditionExpression": condition,
                    "UpdateExpression": ("SET #s = :deleting, #stage = :stage, updated_at = :now "
                                         "REMOVE #ttl, workflow_input, error_message"),
                    "ExpressionAttributeNames": {"#s": "status", "#stage": "stage", "#ttl": "ttl"},
                    "ExpressionAttributeValues": encode(values)}},
        {"Delete": delete},
    ])


def finish_invoice_deletion(job):
    """Set TTL only after both exact object keys have been verified absent."""
    deletion_keys(job)
    if job["status"] != "DELETING":
        raise ValueError("Deletion not pending")
    now = datetime.now(timezone.utc)
    try:
        jobs_table.update_item(
            Key={"job_id": job["job_id"]},
            ConditionExpression=("tenant_id = :tenant AND invoice_id = :invoice AND s3_key = :key "
                                 "AND #s = :deleting AND updated_at = :oldtime"),
            UpdateExpression=("SET #s = :deleted, #stage = :stage, updated_at = :now, "
                              "deleted_at = :now, #ttl = :ttl REMOVE workflow_input, error_message, "
                              "object_version, claimed_at, execution_id, started_at, textract_job_id, textract_status"),
            ExpressionAttributeNames={"#s": "status", "#stage": "stage", "#ttl": "ttl"},
            ExpressionAttributeValues={":tenant": job["tenant_id"], ":invoice": job["invoice_id"],
                ":key": job["s3_key"], ":deleting": "DELETING", ":oldtime": job["updated_at"],
                ":deleted": "DELETED", ":stage": "DELETED", ":now": now.isoformat().replace("+00:00", "Z"),
                ":ttl": int(now.timestamp()) + DELETION_RETENTION_DAYS * 86400},
        )
        return True
    except ClientError as exc:
        if _conditional_failed(exc):
            return False
        raise


def record_invoice_review(tenant_id, invoice_id, execution_id, processed_at, decision):
    """Single immutable extraction attestation, conditional on the live invoice."""
    if decision not in ("VERIFIED", "REJECTED") or not execution_id or not processed_at:
        raise ValueError("Invalid review decision")
    review = {"schema_version": 1, "decision": decision, "reviewer_sub": tenant_id,
              "reviewed_at": utc_now()}
    invoices_table.update_item(
        Key={"tenant_id": tenant_id, "invoice_id": invoice_id},
        UpdateExpression="SET #review = :review",
        ConditionExpression=("attribute_exists(invoice_id) AND tenant_id = :tenant "
                             "AND #status = :completed AND execution_id = :execution "
                             "AND processed_at = :processed AND #quality.#qs = :required "
                             "AND #quality.#version = :version AND attribute_not_exists(#review)"),
        ExpressionAttributeNames={"#review": "human_review", "#status": "status",
                                  "#quality": "quality_assessment", "#qs": "status",
                                  "#version": "schema_version"},
        ExpressionAttributeValues={":review": review, ":tenant": tenant_id,
                                   ":completed": "COMPLETED", ":execution": execution_id,
                                   ":processed": processed_at, ":required": "REVIEW_REQUIRED",
                                   ":version": 1},
    )
    return review
