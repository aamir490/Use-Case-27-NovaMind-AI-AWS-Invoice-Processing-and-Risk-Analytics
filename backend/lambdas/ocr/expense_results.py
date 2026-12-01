"""Bounded asynchronous Textract transport. Not wired into the workflow yet.

Callers must verify tenant/execution ownership and await a trusted completion
notification before collecting results. No cross-page merging is done here.
"""
import hashlib
import json
import re


class ExpenseResultError(RuntimeError):
    """Unusable, incomplete or excessive Textract result."""


class ExpenseNotReady(ExpenseResultError):
    """Textract has not completed the job."""


def _valid_job_id(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value)


def start_expense_job(client, *, bucket, key, version, execution_id,
                      topic_arn, role_arn):
    """Use the claimed object version and stable token; caller owns retries."""
    if not all(isinstance(v, str) and v.strip()
               for v in (bucket, key, version, execution_id, topic_arn, role_arn)):
        raise ValueError("Missing expense job identity or notification configuration")
    if version == "null" or not re.fullmatch(r"[0-9a-f]{64}", execution_id):
        raise ValueError("Invalid expense execution identity or object version")
    token = hashlib.sha256(json.dumps(
        ["expense-v1", execution_id, bucket, key, version],
        separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")).hexdigest()
    result = client.start_expense_analysis(
        DocumentLocation={"S3Object": {"Bucket": bucket, "Name": key, "Version": version}},
        ClientRequestToken=token,
        JobTag=execution_id,
        NotificationChannel={"SNSTopicArn": topic_arn, "RoleArn": role_arn},
    )
    job_id = result.get("JobId")
    if not _valid_job_id(job_id):
        raise ExpenseResultError("Textract returned an invalid job identity")
    return job_id


def collect_expense_results(client, job_id, *, max_pages=20,
                            max_requests=100, max_bytes=16 * 1024 * 1024,
                            before_request=None):
    """Collect successful response fragments with strict resource bounds.

    Preserve all ExpenseDocuments and their indices/page metadata. Fragments
    may repeat an ExpenseIndex; later reconciliation must resolve duplicates
    and conflicts. This return value is for in-Lambda processing, not Step
    Functions state or DynamoDB. Never return partial results as success.
    max_pages is a post-analysis result limit, not a billing limit.
    """
    if not _valid_job_id(job_id):
        raise ValueError("Invalid Textract job identity")
    if any(type(v) is not int or v <= 0 for v in (max_pages, max_requests, max_bytes)):
        raise ValueError("Invalid expense result limits")
    fragments, seen = [], set()
    token = None
    page_count = None
    model_version = None
    size = 0
    for _ in range(max_requests):
        if before_request is not None:
            before_request()
        kwargs = {"JobId": job_id, "MaxResults": 20}
        if token is not None:
            kwargs["NextToken"] = token
        result = client.get_expense_analysis(**kwargs)
        status = result.get("JobStatus")
        if status == "IN_PROGRESS":
            raise ExpenseNotReady("Expense analysis is not ready")
        if status != "SUCCEEDED" or result.get("Warnings"):
            raise ExpenseResultError("Expense analysis did not finish cleanly")
        metadata = result.get("DocumentMetadata") or {}
        pages = metadata.get("Pages")
        if pages is not None:
            if type(pages) is not int or not 1 <= pages <= max_pages:
                raise ExpenseResultError("Document page limit exceeded or invalid")
            if page_count is not None and pages != page_count:
                raise ExpenseResultError("Inconsistent document page count")
            page_count = pages
        version = result.get("AnalyzeExpenseModelVersion")
        if version is not None:
            if model_version is not None and model_version != version:
                raise ExpenseResultError("Inconsistent expense model version")
            model_version = version
        docs = result.get("ExpenseDocuments", [])
        if not isinstance(docs, list) or any(not isinstance(d, dict) for d in docs):
            raise ExpenseResultError("Invalid expense documents")
        size += len(json.dumps(docs, ensure_ascii=True, separators=(",", ":")).encode("utf-8"))
        if size > max_bytes:
            raise ExpenseResultError("Expense result size limit exceeded")
        fragments.extend(docs)
        token = result.get("NextToken")
        if token is None:
            if not fragments or page_count is None:
                raise ExpenseResultError("Missing expense documents or page count")
            return {"ExpenseDocuments": fragments,
                    "DocumentMetadata": {"Pages": page_count},
                    "AnalyzeExpenseModelVersion": model_version}
        if not isinstance(token, str) or not token.strip() or len(token) > 1024 or token in seen:
            raise ExpenseResultError("Invalid or repeated expense pagination token")
        seen.add(token)
    raise ExpenseResultError("Expense result request limit exceeded")
