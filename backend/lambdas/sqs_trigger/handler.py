"""
SQS Trigger Lambda — Bridge between SQS and Step Functions.

S3 PUT → SQS → this Lambda → Step Functions execution

When an invoice is uploaded to S3, S3 sends an event to SQS.
This Lambda reads the SQS message and starts a Step Functions execution
with the correct PipelinePayload structure.

Environment variables (set by CDK):
  STATE_MACHINE_ARN - ARN of the Step Functions state machine
  UPLOADS_BUCKET    - S3 uploads bucket name
  JOBS_TABLE        - DynamoDB jobs table name
"""
import json
import os
import sys
import boto3
import hashlib
import re
from datetime import datetime, timezone
from urllib.parse import unquote_plus
from botocore.exceptions import ClientError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.db import get_job, claim_processing_job, reject_pending_upload

STATE_MACHINE_ARN = os.environ.get("STATE_MACHINE_ARN", "")
UPLOADS_BUCKET = os.environ.get("UPLOADS_BUCKET", "")
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
OCR_PROVIDER = os.environ.get("OCR_PROVIDER", "textract")
NOVA_LIMITS = {"image/png": 3_750_000, "image/jpeg": 3_750_000,
               "application/pdf": 4_500_000}


def upload_limit(content_type):
    if OCR_PROVIDER == "bedrock_nova":
        return NOVA_LIMITS.get(content_type, 0)
    if OCR_PROVIDER == "textract":
        return MAX_UPLOAD_BYTES if content_type in {"image/png", "image/jpeg", "application/pdf", "image/tiff"} else 0
    return 0
_KEY_PATTERN = re.compile(
    r"^invoices/(?P<tenant_id>[^/]+)/(?P<invoice_id>inv_\d{8}_[0-9a-f]{8})"
    r"(?P<extension>\.png|\.jpg|\.pdf|\.tiff)$"
)
_CONTENT_TYPES = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".pdf": "application/pdf",
    ".tiff": "image/tiff",
}


class UploadValidationError(Exception):
    """Raised when an uploaded object is not a supported single-page document."""

sfn = boto3.client("stepfunctions")
s3 = boto3.client("s3")


def handler(event: dict, context) -> dict:
    failures = []
    for record in event.get("Records", []):
        try:
            _process_record(record)
        except Exception as exc:
            print(f"[SQSTrigger] Retry required: {type(exc).__name__}")
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}


def _process_record(record: dict):
    body = json.loads(record["body"])
    for s3_record in body.get("Records", []):
        _process_s3_record(s3_record)


def _process_s3_record(s3_record):
    bucket = s3_record["s3"]["bucket"]["name"]
    obj = s3_record["s3"]["object"]
    key = unquote_plus(obj["key"])
    parsed = _KEY_PATTERN.fullmatch(key)
    if bucket != UPLOADS_BUCKET or not parsed:
        return
    tenant_id, invoice_id = parsed["tenant_id"], parsed["invoice_id"]
    job_id = f"job_{invoice_id}"
    job = get_job(job_id, tenant_id)
    if not job or job.get("invoice_id") != invoice_id or job.get("s3_key") != key:
        return
    if job.get("status") in ("COMPLETED", "FAILED"):
        return
    version = obj.get("versionId")
    if not isinstance(version, str) or not version or version == "null":
        raise ValueError("A versioned S3 event is required")
    if job.get("status") in ("DELETING", "DELETED"):
        # Remove a late version uploaded with an old signed POST. Never restart.
        s3.delete_object(Bucket=bucket, Key=key, VersionId=version)
        return
    if job.get("status") == "PENDING":
        try:
            _validate_uploaded_object(bucket, key, _CONTENT_TYPES[parsed["extension"]], version)
        except UploadValidationError:
            reject_pending_upload(job_id, tenant_id, key)
            return
        execution_id = hashlib.sha256(json.dumps([tenant_id, job_id], separators=(",", ":")).encode()).hexdigest()
        payload = {"tenant_id": tenant_id, "invoice_id": invoice_id, "job_id": job_id,
                   "s3_key": key, "bucket": bucket, "object_version": version,
                   "execution_id": execution_id, "created_at": job["started_at"]}
        workflow_input = json.dumps(payload, sort_keys=True, separators=(",", ":"))
        claim_processing_job(job_id, tenant_id, invoice_id, key, version, execution_id, workflow_input)
        job = get_job(job_id, tenant_id)
    if not job or job.get("status") != "PROCESSING" or job.get("stage") != "STARTING":
        return
    if job.get("object_version") != version:
        return
    # Never restart a stale claim after Step Functions' name-retention window.
    claimed_at = datetime.fromisoformat(job["claimed_at"].replace("Z", "+00:00"))
    if (datetime.now(timezone.utc) - claimed_at).total_seconds() > 86400:
        raise RuntimeError("Stale start claim requires manual reconciliation")
    try:
        sfn.start_execution(stateMachineArn=STATE_MACHINE_ARN, name=job["execution_id"], input=job["workflow_input"])
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ExecutionAlreadyExists":
            raise
        # Standard execution name is reserved; never generate a new name here.
        # Terminal failure reconciliation is handled separately.


def _validate_uploaded_object(bucket: str, key: str, expected_content_type: str, version: str) -> None:
    """Ensure the stored upload is small, correctly typed, and single-page."""
    limit = upload_limit(expected_content_type)
    if not limit:
        raise UploadValidationError("document type not supported by active provider")
    head = s3.head_object(Bucket=bucket, Key=key, VersionId=version)

    size = head.get("ContentLength", 0)
    content_type = (head.get("ContentType") or "").split(";", 1)[0].lower()
    if not 0 < size <= limit:
        raise UploadValidationError("object size is outside the allowed range")
    if content_type != expected_content_type:
        raise UploadValidationError("object content type does not match its approved key")

    sample = s3.get_object(Bucket=bucket, Key=key, VersionId=version, Range="bytes=0-65535")["Body"].read()

    actual_content_type = _content_type_from_signature(sample)
    if actual_content_type != expected_content_type:
        raise UploadValidationError("object signature does not match its approved key")
    if actual_content_type == "application/pdf" and not _is_single_page_pdf(bucket, key, version):
        raise UploadValidationError("multi-page or unsupported PDF")
    if actual_content_type == "image/tiff" and not _is_single_page_tiff(sample):
        raise UploadValidationError("multi-page or unsupported TIFF")


def _content_type_from_signature(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if data.startswith(b"%PDF-"):
        return "application/pdf"
    if data.startswith((b"II*\x00", b"MM\x00*")):
        return "image/tiff"
    return None


def _is_single_page_pdf(bucket: str, key: str, version: str) -> bool:
    """Accept only PDFs with exactly one explicit page object until Phase 06."""
    data = s3.get_object(Bucket=bucket, Key=key, VersionId=version)["Body"].read(MAX_UPLOAD_BYTES + 1)
    return len(re.findall(rb"/Type\s*/Page(?!s)\b", data)) == 1


def _is_single_page_tiff(data: bytes) -> bool:
    """Read the first classic-TIFF IFD and reject chained pages/BigTIFF."""
    if len(data) < 8:
        return False
    byte_order = "little" if data.startswith(b"II") else "big"
    if int.from_bytes(data[2:4], byte_order) != 42:
        return False
    ifd_offset = int.from_bytes(data[4:8], byte_order)
    if ifd_offset + 2 > len(data):
        return False
    entry_count = int.from_bytes(data[ifd_offset:ifd_offset + 2], byte_order)
    next_ifd_offset = ifd_offset + 2 + entry_count * 12
    if next_ifd_offset + 4 > len(data):
        return False
    return int.from_bytes(data[next_ifd_offset:next_ifd_offset + 4], byte_order) == 0
