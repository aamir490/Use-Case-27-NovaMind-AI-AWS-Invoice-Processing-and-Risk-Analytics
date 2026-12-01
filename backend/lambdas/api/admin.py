"""Read-only, Cognito-group-authorized operational aggregates."""
import os
import sys
from collections import Counter
from botocore.config import Config
from datetime import datetime, timedelta, timezone

import boto3

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.response import error, success, unauthorized

INVOICES_TABLE = os.environ.get("INVOICES_TABLE", "invoices")
JOBS_TABLE = os.environ.get("JOBS_TABLE", "processing_jobs")
ADMIN_GROUP = os.environ.get("ADMIN_GROUP", "invoice-admins")
sdk_config = Config(connect_timeout=1, read_timeout=2, retries={"mode": "standard", "total_max_attempts": 1})
dynamodb = boto3.resource("dynamodb", config=sdk_config)
cloudwatch = boto3.client("cloudwatch", config=sdk_config)
MAX_SCAN_PAGES = 10
invoices_table = dynamodb.Table(INVOICES_TABLE)
jobs_table = dynamodb.Table(JOBS_TABLE)


def _groups(event):
    try:
        value = event["requestContext"]["authorizer"]["claims"].get("cognito:groups", [])
    except (AttributeError, KeyError, TypeError):
        return set()
    if isinstance(value, str):
        return {part.strip() for part in value.strip("[]").split(",") if part.strip()}
    return {group for group in value if isinstance(group, str)} if isinstance(value, list) else set()


def _count_jobs():
    counts = Counter()
    kwargs = {"ProjectionExpression": "#status", "ExpressionAttributeNames": {"#status": "status"}, "Limit": 100}
    for _ in range(MAX_SCAN_PAGES):
        page = jobs_table.scan(**kwargs)
        counts.update(item.get("status", "UNKNOWN") for item in page.get("Items", []))
        if not page.get("LastEvaluatedKey"):
            return dict(counts)
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    raise ValueError("Admin job coverage limit")


def _pending_reviews():
    count = 0
    kwargs = {"ProjectionExpression": "quality_assessment, human_review", "Limit": 100}
    for _ in range(MAX_SCAN_PAGES):
        page = invoices_table.scan(**kwargs)
        for item in page.get("Items", []):
            quality = item.get("quality_assessment") or {}
            if quality.get("status") == "REVIEW_REQUIRED" and not item.get("human_review"):
                count += 1
        if not page.get("LastEvaluatedKey"):
            return count
        kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    raise ValueError("Admin review coverage limit")


def _llmops_metrics():
    """Read only aggregate counters; no prompts, invoices, users, or credentials."""
    end = datetime.now(timezone.utc)
    start = end - timedelta(hours=24)
    values = {}
    for metric in ("LLMRequests", "LLMToolInvocations", "LLMThrottles", "LLMProviderFailures", "LLMSchemaValidationFailures"):
        response = cloudwatch.get_metric_statistics(Namespace="FinMindAI/LLMOps", MetricName=metric, StartTime=start, EndTime=end, Period=86400, Statistics=["Sum"])
        values[metric] = round(sum(float(point.get("Sum", 0)) for point in response.get("Datapoints", [])), 6)
    return {"window_hours": 24, "request_count": int(values["LLMRequests"]), "tool_invocation_count": int(values["LLMToolInvocations"]), "throttles": int(values["LLMThrottles"]), "provider_failures": int(values["LLMProviderFailures"]), "schema_validation_failures": int(values["LLMSchemaValidationFailures"]), "estimated_cost_usd": None, "cost_note": "Cost estimate unavailable until pricing for both inference components is configured and validated. Not an AWS billing record."}


def handler(event, context):
    if ADMIN_GROUP not in _groups(event):
        return unauthorized("Unauthorized", event=event)
    try:
        jobs = _count_jobs()
        known = {"PENDING", "PROCESSING", "COMPLETED", "FAILED", "DELETED",
                 "DELETION_PENDING", "DELETE_PENDING", "DELETING"}
        deletion_pending = sum(jobs.get(value, 0) for value in ("DELETION_PENDING", "DELETE_PENDING", "DELETING"))
        unknown = sum(value for status, value in jobs.items() if status not in known)
        return success({
            "jobs": {"total": sum(jobs.values()), "pending": jobs.get("PENDING", 0),
                     "processing": jobs.get("PROCESSING", 0), "completed": jobs.get("COMPLETED", 0),
                     "failed": jobs.get("FAILED", 0), "deleted": jobs.get("DELETED", 0),
                     "deletion_pending": deletion_pending, "unknown": unknown},
            "pending_reviews": _pending_reviews(),
            "system_status": "AGGREGATES_AVAILABLE",
            "llmops": _llmops_metrics(),
        }, event=event)
    except Exception as exc:
        print(f"[Admin] aggregate query failed: {type(exc).__name__}")
        return error("Operational metrics unavailable", event=event)
