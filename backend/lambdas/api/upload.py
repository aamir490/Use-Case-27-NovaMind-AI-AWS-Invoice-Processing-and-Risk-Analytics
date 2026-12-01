"""
API Lambda — POST /invoices/upload-url

Returns a pre-signed S3 URL so the frontend can upload directly to S3.
Creates a processing_job record in DynamoDB with PENDING status.

Environment variables (set by CDK):
  UPLOADS_BUCKET - S3 bucket name for invoice uploads
  JOBS_TABLE     - DynamoDB processing jobs table
"""
import json
import os
import sys
import uuid
import boto3
from datetime import datetime, timezone
from botocore.exceptions import ClientError

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from shared.db import create_job
from shared.response import TenantIdentityError, success, bad_request, error, unauthorized, get_tenant_id

UPLOADS_BUCKET = os.environ.get("UPLOADS_BUCKET", "")
PRESIGNED_URL_EXPIRY = 300  # 5 minutes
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

ALLOWED_CONTENT_TYPES = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "application/pdf": ".pdf",
    "image/tiff": ".tiff",
}

s3 = boto3.client("s3")


def handler(event: dict, context) -> dict:
    try:
        tenant_id = get_tenant_id(event)
        body = json.loads(event.get("body") or "{}")

        content_type = body.get("content_type", "image/png")
        filename = body.get("filename", "invoice.png")

        if not isinstance(content_type, str) or not upload_limit(content_type):
            return bad_request("Unsupported document type for active extraction provider", event=event)
        limit = upload_limit(content_type)

        ext = ALLOWED_CONTENT_TYPES[content_type]
        date_prefix = datetime.now(timezone.utc).strftime("%Y%m%d")
        unique_id = uuid.uuid4().hex[:8]
        invoice_id = f"inv_{date_prefix}_{unique_id}"
        s3_key = f"invoices/{tenant_id}/{invoice_id}{ext}"

        # Create the processing job record
        job_id = f"job_{invoice_id}"
        create_job(job_id, invoice_id, tenant_id, s3_key)

        # A POST policy lets S3 enforce size and content type instead of
        # relying on the browser's validation.
        presigned_post = s3.generate_presigned_post(
            Bucket=UPLOADS_BUCKET,
            Key=s3_key,
            Fields={"Content-Type": content_type},
            Conditions=[
                {"Content-Type": content_type},
                ["content-length-range", 1, limit],
            ],
            ExpiresIn=PRESIGNED_URL_EXPIRY,
        )

        print(f"[Upload] Pre-signed URL generated | invoice_id={invoice_id} | tenant={tenant_id}")

        return success({
            "invoice_id": invoice_id,
            "job_id": job_id,
            "upload_url": presigned_post["url"],
            "upload_fields": presigned_post["fields"],
            "s3_key": s3_key,
            "expires_in": PRESIGNED_URL_EXPIRY,
        }, status_code=201, event=event)

    except TenantIdentityError:
        return unauthorized(event=event)
    except ValueError as e:
        return bad_request(str(e), event=event)
    except ClientError as e:
        print(f"[Upload] AWS error: {e}")
        return error("Failed to generate upload URL", event=event)
    except Exception as e:
        print(f"[Upload] Unexpected error: {e}")
        return error("Internal server error", event=event)
