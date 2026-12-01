"""Scheduled recovery for abandoned uploads and Standard workflow terminal failures."""
import os
from datetime import datetime, timezone, timedelta

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from botocore.exceptions import ClientError

from shared.db import (jobs_table, get_job, fail_stale_job, deletion_keys,
                       finish_invoice_deletion, DELETION_GRACE_MINUTES)

STATE_MACHINE_ARN = os.environ.get("STATE_MACHINE_ARN", "")
INDEX_NAME = "job-status-updated-index"
UPLOADS_BUCKET = os.environ.get("UPLOADS_BUCKET", "")
PROCESSED_BUCKET = os.environ.get("PROCESSED_BUCKET", "")
s3 = boto3.client("s3", config=Config(connect_timeout=3, read_timeout=5,
                                    retries={"total_max_attempts": 2}))
sfn = boto3.client("stepfunctions", config=Config(connect_timeout=3, read_timeout=5,
                                              retries={"total_max_attempts": 2}))


def _timestamp(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _execution_arn(name):
    prefix, sep, machine = STATE_MACHINE_ARN.partition(":stateMachine:")
    if not sep or not machine or ":" in machine or not name or ":" in name:
        raise ValueError("Invalid state machine or execution name")
    return f"{prefix}:execution:{machine}:{name}"


def reconcile_job(candidate, now):
    # A GSI is eventually consistent. Read current state from the base table.
    job = get_job(candidate["job_id"], candidate["tenant_id"])
    if not job or job.get("status") != candidate["status"]:
        return False
    age = now - _timestamp(job["updated_at"])
    if job["status"] == "PENDING":
        if age >= timedelta(minutes=30) and not job.get("execution_id"):
            return fail_stale_job(job, "UPLOAD_EXPIRED")
        return False
    if job["status"] != "PROCESSING" or age < timedelta(minutes=10):
        return False
    if not job.get("execution_id"):
        # Legacy job: cannot prove which workflow owns it; alert instead of guessing.
        raise ValueError("Processing job has no execution identity")
    try:
        response = sfn.describe_execution(executionArn=_execution_arn(job["execution_id"]))
    except ClientError as exc:
        if exc.response.get("Error", {}).get("Code") != "ExecutionDoesNotExist":
            raise
        # Missing executions may reflect eventual consistency or a delayed start.
        if job.get("stage") == "STARTING" and age >= timedelta(minutes=30):
            return fail_stale_job(job, "START_EXPIRED")
        if age >= timedelta(minutes=30):
            raise RuntimeError("Active job references a missing execution")
        return False
    stage = {"FAILED": "WORKFLOW_FAILED", "TIMED_OUT": "WORKFLOW_TIMED_OUT",
             "ABORTED": "WORKFLOW_ABORTED", "SUCCEEDED": "RESULT_MISSING"}.get(response["status"])
    return fail_stale_job(job, stage) if stage else False


def _time_budget(context):
    if context and context.get_remaining_time_in_millis() < 18000:
        raise RuntimeError("Deletion time budget exceeded")


def _exact_versions(bucket, key, context):
    if not bucket:
        raise RuntimeError("Deletion bucket not configured")
    paginator = s3.get_paginator("list_object_versions")
    for page in paginator.paginate(Bucket=bucket, Prefix=key):
        _time_budget(context)
        for entry in page.get("Versions", []) + page.get("DeleteMarkers", []):
            if entry["Key"] == key:
                yield {"Key": key, "VersionId": entry["VersionId"]}


def purge_exact_key(bucket, key, context=None):
    # Collect a bounded chunk before deleting, then restart listing from the
    # beginning. No cursor refers to a version removed by this invocation.
    for _ in range(5):
        batch = []
        for entry in _exact_versions(bucket, key, context):
            batch.append(entry)
            if len(batch) == 1000:
                break
        if not batch:
            return
        _time_budget(context)
        response = s3.delete_objects(Bucket=bucket, Delete={"Objects": batch, "Quiet": True})
        if response.get("Errors"):
            raise RuntimeError("S3 version cleanup incomplete")
    if next(_exact_versions(bucket, key, context), None) is not None:
        raise RuntimeError("More S3 versions need cleanup")


def reconcile_deletion(candidate, now, context=None):
    job = get_job(candidate["job_id"], candidate["tenant_id"])
    if not job or job.get("status") != "DELETING":
        return False
    if now - _timestamp(job["updated_at"]) < timedelta(minutes=DELETION_GRACE_MINUTES):
        return False
    original, processed = deletion_keys(job)
    purge_exact_key(UPLOADS_BUCKET, original, context)
    purge_exact_key(PROCESSED_BUCKET, processed, context)
    # Check both again before finalizing. Late upload events are also handled by SQS.
    if (next(_exact_versions(UPLOADS_BUCKET, original, context), None) is not None
            or next(_exact_versions(PROCESSED_BUCKET, processed, context), None) is not None):
        raise RuntimeError("S3 object reappeared during deletion")
    _time_budget(context)
    return finish_invoice_deletion(job)


def handler(event, context):
    now = datetime.now(timezone.utc)
    inspected = failed = deleted = errors = 0
    for status, minutes in (("PENDING", 30), ("PROCESSING", 10), ("DELETING", DELETION_GRACE_MINUTES)):
        cutoff = (now - timedelta(minutes=minutes)).isoformat().replace("+00:00", "Z")
        kwargs = {"IndexName": INDEX_NAME,
                  "KeyConditionExpression": Key("status").eq(status) & Key("updated_at").lt(cutoff),
                  "Limit": 50}
        while True:
            page = jobs_table.query(**kwargs)
            for candidate in page.get("Items", []):
                if context and context.get_remaining_time_in_millis() < 18000:
                    raise RuntimeError("Reconciliation time budget exceeded")
                inspected += 1
                try:
                    if status == "DELETING":
                        deleted += int(reconcile_deletion(candidate, now, context))
                    else:
                        failed += int(reconcile_job(candidate, now))
                except Exception as exc:
                    errors += 1
                    print(f"[Reconcile] job inspection failed: {type(exc).__name__}")
            if not page.get("LastEvaluatedKey"):
                break
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]
    print(f"[Reconcile] inspected={inspected} marked_failed={failed} deleted={deleted} errors={errors}")
    if errors:
        raise RuntimeError("One or more jobs need reconciliation")
    return {"inspected": inspected, "marked_failed": failed, "deleted": deleted}
