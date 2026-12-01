"""Phase 06B.3A: durable Textract completion coordination.

Not wired to a Lambda entry point or CDK yet. The caller must use the
existing OCR stage transition, trusted internal execution events and a
queue restricted to the expected SNS topic. No task token or raw OCR data
is stored here. All reads are strongly consistent.
"""
import json
import re
from datetime import datetime, timezone

from expense_results import ExpenseResultError, start_expense_job, collect_expense_results
from expense_pages import normalize_expense_pages

_KEY = re.compile(r"invoices/([A-Za-z0-9_-]+)/(inv_[0-9]{8}_[0-9a-f]{8})\.(pdf|png|jpg|tiff)")
_JOB = re.compile(r"[A-Za-z0-9_-]{1,64}")
_EXEC = re.compile(r"[0-9a-f]{64}")


class CompletionNotBound(ExpenseResultError):
    """The SNS notification arrived before the Start response was persisted."""


def _now():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _key_identity(key):
    match = _KEY.fullmatch(key) if isinstance(key, str) else None
    if not match:
        raise ExpenseResultError("Invalid invoice object identity")
    tenant, invoice, _ = match.groups()
    return tenant, invoice, f"job_{invoice}"


def _valid_id(value, pattern):
    return isinstance(value, str) and pattern.fullmatch(value) is not None


def _read(table, job_id):
    return table.get_item(Key={"job_id": job_id}, ConsistentRead=True).get("Item")


def _owned_job(table, event, bucket):
    tenant, invoice, job_id = _key_identity(event.get("s3_key"))
    version, execution = event.get("object_version"), event.get("execution_id")
    if (not bucket or event.get("bucket") != bucket or event.get("tenant_id") != tenant
            or event.get("invoice_id") != invoice or event.get("job_id") != job_id
            or not isinstance(version, str) or not version.strip() or version == "null"
            or not _valid_id(execution, _EXEC)):
        raise ExpenseResultError("Invalid workflow ownership")
    job = _read(table, job_id)
    if (not job or any(job.get(k) != event.get(k) for k in
                       ("job_id", "tenant_id", "invoice_id", "s3_key", "object_version", "execution_id"))
            or job.get("status") != "PROCESSING" or job.get("stage") != "OCR"):
        raise ExpenseResultError("Workflow does not own an active OCR job")
    return job


def _condition(job):
    return ("tenant_id = :tenant AND invoice_id = :invoice AND s3_key = :key "
            "AND object_version = :version AND execution_id = :execution "
            "AND #s = :active AND #stage = :ocr"), {
                ":tenant": job["tenant_id"], ":invoice": job["invoice_id"],
                ":key": job["s3_key"], ":version": job["object_version"],
                ":execution": job["execution_id"], ":active": "PROCESSING", ":ocr": "OCR",
            }


def begin_async_ocr(table, client, event, *, bucket, topic_arn, role_arn):
    """Bind a provider JobId to the already-claimed version and execution.

    Caller must transition STARTING -> OCR first. The current proposed
    workflow deadline is well below the seven-day Textract token lifetime;
    additionally refuse start/retry after one day from the original claim.
    A lost Start response can be retried with the identical request.
    """
    job = _owned_job(table, event, bucket)
    claimed = datetime.fromisoformat(job["claimed_at"].replace("Z", "+00:00"))
    age = (datetime.now(timezone.utc) - claimed).total_seconds()
    if not 0 <= age < 86400:
        raise ExpenseResultError("Stale or invalid OCR start claim")
    existing = job.get("textract_job_id")
    if existing is not None:
        if not _valid_id(existing, _JOB):
            raise ExpenseResultError("Invalid stored Textract job identity")
        return existing
    provider_id = start_expense_job(client, bucket=bucket, key=job["s3_key"],
                                    version=job["object_version"], execution_id=job["execution_id"],
                                    topic_arn=topic_arn, role_arn=role_arn)
    condition, values = _condition(job)
    table.update_item(Key={"job_id": job["job_id"]},
        ConditionExpression=condition + " AND (attribute_not_exists(textract_job_id) OR textract_job_id = :provider)",
        UpdateExpression="SET textract_job_id = :provider, updated_at = :now",
        ExpressionAttributeNames={"#s": "status", "#stage": "stage"},
        ExpressionAttributeValues={**values, ":provider": provider_id, ":now": _now()})
    return provider_id


def record_completion(table, sqs_record, *, bucket, topic_arn):
    """Record a trusted SNS-envelope SQS notification; raise to retry races.

    The queue policy must allow SendMessage only from the dedicated SNS
    topic, and the topic must restrict Publish to the Textract role. An
    envelope TopicArn check alone is NOT message authentication.
    """
    envelope = json.loads(sqs_record["body"])
    if (not topic_arn or envelope.get("TopicArn") != topic_arn
            or envelope.get("Type") != "Notification"):
        raise ExpenseResultError("Unexpected completion notification source")
    notice = json.loads(envelope["Message"])
    location = notice.get("DocumentLocation") or {}
    key = location.get("S3ObjectName")
    tenant, invoice, job_id = _key_identity(key)
    provider_id, execution, status = notice.get("JobId"), notice.get("JobTag"), notice.get("Status")
    if (not bucket or location.get("S3Bucket") != bucket or notice.get("API") != "StartExpenseAnalysis"
            or not _valid_id(provider_id, _JOB) or not _valid_id(execution, _EXEC)
            or status not in ("SUCCEEDED", "FAILED", "ERROR", "PARTIAL_SUCCESS")):
        raise ExpenseResultError("Invalid completion notification")
    job = _read(table, job_id)
    # Terminal/deleted or unknown job: delayed notifications cannot reopen it.
    if not job or job.get("status") != "PROCESSING" or job.get("stage") != "OCR":
        return False
    if (job.get("job_id") != job_id or job.get("tenant_id") != tenant
            or job.get("invoice_id") != invoice or job.get("s3_key") != key
            or job.get("execution_id") != execution
            or not isinstance(job.get("object_version"), str) or not job["object_version"].strip()
            or job["object_version"] == "null"):
        raise ExpenseResultError("Completion ownership mismatch")
    if job.get("textract_job_id") is None:
        raise CompletionNotBound("Completion arrived before provider job binding")
    if job["textract_job_id"] != provider_id:
        raise ExpenseResultError("Completion provider job mismatch")
    status = "SUCCEEDED" if status == "SUCCEEDED" else "FAILED"
    old = job.get("textract_status")
    if old == status:
        return False
    if old is not None:
        raise ExpenseResultError("Conflicting terminal completion")
    condition, values = _condition(job)
    table.update_item(Key={"job_id": job_id},
        ConditionExpression=condition + " AND textract_job_id = :provider AND attribute_not_exists(textract_status)",
        UpdateExpression="SET textract_status = :result, updated_at = :now",
        ExpressionAttributeNames={"#s": "status", "#stage": "stage"},
        ExpressionAttributeValues={**values, ":provider": provider_id, ":result": status, ":now": _now()})
    return True


def completion_state(table, event, *, bucket):
    """Small state for a future Step Functions Wait/Choice loop (no Textract call)."""
    job = _owned_job(table, event, bucket)
    state = job.get("textract_status")
    if not _valid_id(job.get("textract_job_id"), _JOB):
        raise ExpenseResultError("Missing provider job binding")
    if state not in (None, "SUCCEEDED", "FAILED"):
        raise ExpenseResultError("Invalid stored completion state")
    return state or "WAITING"


def collect_owned_pages(table, client, event, *, bucket, before_request=None):
    """Collect only the bound successful job, with a fresh fence on every page.

    Return page evidence in memory only. The caller must not put it into
    Step Functions state or store it until ownership and size checks pass.
    """
    job = _owned_job(table, event, bucket)
    provider_id = job.get("textract_job_id")
    if not _valid_id(provider_id, _JOB) or job.get("textract_status") != "SUCCEEDED":
        raise ExpenseResultError("OCR completion not successful")
    def fence():
        if before_request is not None:
            before_request()
        current = _owned_job(table, event, bucket)
        if current.get("textract_job_id") != provider_id or current.get("textract_status") != "SUCCEEDED":
            raise ExpenseResultError("OCR completion binding changed")
    result = collect_expense_results(client, provider_id, before_request=fence)
    pages = normalize_expense_pages(result)
    fence()
    return pages
