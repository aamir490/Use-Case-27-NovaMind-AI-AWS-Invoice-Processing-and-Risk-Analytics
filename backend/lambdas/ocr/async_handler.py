"""Feature-gated single-page PDF pilot. No multi-page upload activation."""
import json
import os
import time

import boto3
from botocore.config import Config
from shared.db import jobs_table, update_job_status
from async_workflow import begin_async_ocr, completion_state, collect_owned_pages, record_completion
from expense_results import ExpenseResultError
from ocr_parser import parse_expense_document

BUCKET = os.environ.get("UPLOADS_BUCKET", "")
TOPIC = os.environ.get("TEXTRACT_TOPIC_ARN", "")
ROLE = os.environ.get("TEXTRACT_ROLE_ARN", "")
# The state includes only bounded structured data, not the raw provider response.
MAX_STATE_BYTES = 48 * 1024
textract = boto3.client("textract", config=Config(connect_timeout=3, read_timeout=8,
                                                  retries={"total_max_attempts": 2}))


def _pilot_event(event):
    if not isinstance(event, dict) or not event.get("s3_key", "").endswith(".pdf"):
        raise ExpenseResultError("Async pilot supports PDF only")
    if not BUCKET or not TOPIC or not ROLE or event.get("bucket") != BUCKET:
        raise ExpenseResultError("Async OCR configuration or bucket mismatch")


def start(event, context):
    _pilot_event(event)
    update_job_status(event["job_id"], event["tenant_id"], "PROCESSING", "OCR",
                      execution_id=event["execution_id"])
    begin_async_ocr(jobs_table, textract, event, bucket=BUCKET, topic_arn=TOPIC, role_arn=ROLE)
    return event


def status(event, context):
    _pilot_event(event)
    return {"state": completion_state(jobs_table, event, bucket=BUCKET)}


def _bounded_output(event, pages, elapsed_ms):
    # No cross-page merging or multi-invoice financial calculation in this pilot.
    if (pages["page_count"] != 1 or pages["review_required"]
            or len(pages["expense_pages"]) != 1):
        raise ExpenseResultError("Document requires review; async pilot cannot reconcile it")
    page = pages["expense_pages"][0]
    structured, text = parse_expense_document({"ExpenseDocuments": [{
        "SummaryFields": page["summary_fields"],
        "LineItemGroups": page["line_item_groups"],
        "Blocks": [{"BlockType": "LINE", "Text": line["text"]}
                   for line in pages["page_text"][0]["lines"]],
    }]})
    if not text or not any(structured.get(k) for k in ("invoice_number", "vendor_name", "total_amount")):
        raise ExpenseResultError("Insufficient invoice evidence")
    structured["invoice_id"] = structured.get("invoice_id") or event["invoice_id"]
    clean_event = {k: v for k, v in event.items() if k != "ocr_completion"}
    output = {**clean_event, "ocr_data": {**structured, "text_lines": text,
                                         "ocr_time_ms": elapsed_ms}}
    if len(json.dumps(output, ensure_ascii=True, separators=(",", ":")).encode("utf-8")) > MAX_STATE_BYTES:
        raise ExpenseResultError("OCR state payload exceeds pilot limit")
    return output


def collect(event, context):
    _pilot_event(event)
    started = time.monotonic()
    def deadline():
        if context.get_remaining_time_in_millis() < 30_000:
            raise ExpenseResultError("Insufficient result collection time")
    pages = collect_owned_pages(jobs_table, textract, event, bucket=BUCKET, before_request=deadline)
    return _bounded_output(event, pages, int((time.monotonic() - started) * 1000))


def completion(event, context):
    # SQS event source must enable ReportBatchItemFailures.
    failures = []
    for record in event.get("Records", []):
        try:
            record_completion(jobs_table, record, bucket=BUCKET, topic_arn=TOPIC)
        except Exception as exc:
            print(f"[TextractCompletion] Retry required: {type(exc).__name__}")
            failures.append({"itemIdentifier": record["messageId"]})
    return {"batchItemFailures": failures}
