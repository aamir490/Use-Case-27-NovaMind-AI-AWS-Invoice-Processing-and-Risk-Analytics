"""
OCR Lambda — Step 1 of the invoice processing pipeline.

Triggered by SQS (which is triggered by S3 PUT event).
Calls Textract AnalyzeExpense to extract structured data from the invoice image.
Returns structured data to Step Functions for the next stage.

Environment variables (set by CDK):
  UPLOADS_BUCKET   - S3 bucket name where invoices are uploaded
  JOBS_TABLE       - DynamoDB table for processing job status
"""
import json
import os
import sys
import boto3
import time
from botocore.config import Config
from botocore.exceptions import ClientError, BotoCoreError

# Allow importing from the shared package when running in Lambda
# In Lambda the /var/task directory is the package root
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.db import update_job_status
from shared.exceptions import OCRError, UnsupportedFileTypeError
from ocr_parser import parse_expense_document
from nova_provider import extract as extract_nova

SUPPORTED_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".tiff", ".tif")
UPLOADS_BUCKET = os.environ.get("UPLOADS_BUCKET", "")
OCR_PROVIDER = os.environ.get("OCR_PROVIDER", "textract")


def _nova_clients():
    cfg = Config(connect_timeout=3, read_timeout=35, retries={"mode":"standard","total_max_attempts":1})
    s3_cfg = Config(connect_timeout=3, read_timeout=5, retries={"mode":"standard","total_max_attempts":1})
    return boto3.client("s3", config=s3_cfg), boto3.client("bedrock-runtime", config=cfg)

# AnalyzeExpense has no client request token. Avoid hidden SDK replays after
# ambiguous timeouts or service errors; only explicit throttles are retried by SFN.
textract = boto3.client("textract", config=Config(connect_timeout=3, read_timeout=35,
                                                  retries={"mode": "standard", "total_max_attempts": 1}))


class OCRThrottled(OCRError):
    """Provider explicitly declined the request due to a rate limit."""


THROTTLE_CODES = frozenset(("ThrottlingException", "ProvisionedThroughputExceededException"))



def handler(event: dict, context) -> dict:
    """
    Step Functions passes the PipelinePayload dict as the event.

    Input:  { invoice_id, tenant_id, s3_key, job_id }
    Output: same dict + ocr_data (structured invoice fields + text_lines)
    """
    invoice_id = event["invoice_id"]
    tenant_id = event["tenant_id"]
    s3_key = event["s3_key"]
    job_id = event["job_id"]
    bucket = event.get("bucket", UPLOADS_BUCKET)

    print("[OCR] Starting synchronous analysis")

    # Update job status
    update_job_status(job_id, tenant_id, "PROCESSING", "OCR", execution_id=event["execution_id"])

    # Validate file type
    if not s3_key.lower().endswith(SUPPORTED_EXTENSIONS):
        ext = s3_key.rsplit(".", 1)[-1] if "." in s3_key else "unknown"
        raise UnsupportedFileTypeError(
            f"Unsupported file type '.{ext}'. Supported: {', '.join(SUPPORTED_EXTENSIONS)}"
        )

    # Leave a margin for the provider call and serialization before Lambda timeout.
    if context is not None and context.get_remaining_time_in_millis() < 45_000:
        raise OCRError("Insufficient synchronous OCR time")
    start_time = time.monotonic()

    if OCR_PROVIDER == "bedrock_nova":
        if bucket != UPLOADS_BUCKET or not UPLOADS_BUCKET:
            raise OCRError("Unexpected uploads bucket")
        print("[OCR] Provider: bedrock_nova")
        s3_client, runtime_client = _nova_clients()
        invoice_data, text_lines = extract_nova(event, bucket, s3_client, runtime_client, context)
    elif OCR_PROVIDER == "textract":
        try:
            response = textract.analyze_expense(
                Document={"S3Object": {"Bucket": bucket, "Name": s3_key, "Version": event["object_version"]}}
            )
        except ClientError as e:
            if e.response.get("Error", {}).get("Code") in THROTTLE_CODES:
                print("[OCR] Provider explicitly throttled request")
                raise OCRThrottled("Textract rate limit") from None
            code = str(e.response.get("Error", {}).get("Code", "Unknown"))
            safe_code = code if code.isascii() and code.isalnum() and len(code) <= 80 else "Unknown"
            print(f"[OCR] Textract error code: {safe_code}")
            raise OCRError("Textract analysis failed") from None
        except BotoCoreError:
            print("[OCR] Provider transport failure; outcome uncertain")
            raise OCRError("Textract transport failure") from None

        documents = response.get("ExpenseDocuments") if isinstance(response, dict) else None
        if not isinstance(documents, list) or len(documents) != 1 or not isinstance(documents[0], dict):
            raise OCRError("Expected exactly one expense document")
        try:
            invoice_data, text_lines = parse_expense_document(response)
        except (TypeError, ValueError, AttributeError, KeyError, IndexError, OverflowError):
            raise OCRError("Invalid Textract extraction structure") from None
    else:
        raise OCRError("Unknown extraction provider")
    # Match the async pilot's minimum evidence gate. Low-confidence usable
    # results still progress to deterministic quality assessment and review.
    if not text_lines or not any(isinstance(invoice_data.get(k), str) and invoice_data[k].strip()
                                 for k in ("invoice_number", "vendor_name", "total_amount")):
        raise OCRError("Insufficient invoice evidence")

    # Use invoice_id from payload if Textract didn't find one in the document
    if not invoice_data.get("invoice_id"):
        invoice_data["invoice_id"] = invoice_id

    elapsed_ms = int((time.monotonic() - start_time) * 1000)
    print(f"[OCR] Completed in {elapsed_ms}ms | fields extracted: {list(invoice_data.keys())}")

    output = {
        **event,
        "ocr_data": {
            **invoice_data,
            "text_lines": text_lines,
            "ocr_time_ms": elapsed_ms,
        },
    }
    if len(json.dumps(output, ensure_ascii=True, separators=(",", ":")).encode("utf-8")) > 48 * 1024:
        raise OCRError("OCR state payload exceeds safe limit")
    return output
