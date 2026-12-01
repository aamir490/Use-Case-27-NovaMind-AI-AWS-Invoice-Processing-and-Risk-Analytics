"""Security controls around direct-to-S3 invoice uploads."""
import importlib.util
import pytest
import io
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../lambdas"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../../lambdas/api"))

import upload

_TRIGGER_PATH = Path(__file__).parents[2] / "lambdas" / "sqs_trigger" / "handler.py"
_spec = importlib.util.spec_from_file_location("sqs_trigger_handler", _TRIGGER_PATH)
sqs_trigger = importlib.util.module_from_spec(_spec)
assert _spec.loader
_spec.loader.exec_module(sqs_trigger)


def _upload_event():
    return {
        "requestContext": {"authorizer": {"claims": {"sub": "tenant-a"}}},
        "body": json.dumps({"filename": "invoice.png", "content_type": "image/png"}),
    }


def _s3_record(key="invoices/tenant-a/inv_20261128_deadbeef.png", bucket="uploads"):
    return {
        "body": json.dumps({"Records": [{"s3": {"bucket": {"name": bucket}, "object": {"key": key, "versionId": "version-1"}}}]})
    }


def _matching_job(extension="png"):
    return {"job_id": "job_inv_20261128_deadbeef", "invoice_id": "inv_20261128_deadbeef", "tenant_id": "tenant-a",
            "s3_key": f"invoices/tenant-a/inv_20261128_deadbeef.{extension}", "status": "PENDING",
            "started_at": datetime.now(timezone.utc).isoformat()}


def _capture_rejection(monkeypatch, updates):
    monkeypatch.setattr(sqs_trigger, "reject_pending_upload", lambda job, tenant, key: updates.append((job, tenant, "FAILED", "VALIDATION", "Upload validation failed")))


def test_upload_policy_enforces_content_type_and_ten_megabyte_limit(monkeypatch):
    monkeypatch.setattr(upload, "OCR_PROVIDER", "textract")
    monkeypatch.setattr(upload, "create_job", lambda *args: True)
    calls = []
    monkeypatch.setattr(
        upload.s3,
        "generate_presigned_post",
        lambda **kwargs: calls.append(kwargs) or {"url": "https://uploads", "fields": {"key": kwargs["Key"]}},
    )

    response = upload.handler(_upload_event(), None)

    assert response["statusCode"] == 201
    assert calls[0]["Fields"] == {"Content-Type": "image/png"}
    assert {"Content-Type": "image/png"} in calls[0]["Conditions"]
    assert ["content-length-range", 1, 10 * 1024 * 1024] in calls[0]["Conditions"]


def test_oversized_object_is_rejected_before_workflow_start(monkeypatch):
    monkeypatch.setattr(sqs_trigger, "UPLOADS_BUCKET", "uploads")
    monkeypatch.setattr(sqs_trigger, "get_job", lambda *args: _matching_job())
    monkeypatch.setattr(
        sqs_trigger.s3,
        "head_object",
        lambda **kwargs: {"ContentLength": 10 * 1024 * 1024 + 1, "ContentType": "image/png"},
    )
    updates = []
    _capture_rejection(monkeypatch, updates)
    monkeypatch.setattr(sqs_trigger.sfn, "start_execution", lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not start")))

    sqs_trigger._process_record(_s3_record())

    assert updates == [("job_inv_20261128_deadbeef", "tenant-a", "FAILED", "VALIDATION", "Upload validation failed")]


def test_signature_mismatch_is_rejected_before_workflow_start(monkeypatch):
    monkeypatch.setattr(sqs_trigger, "UPLOADS_BUCKET", "uploads")
    monkeypatch.setattr(sqs_trigger, "get_job", lambda *args: _matching_job())
    monkeypatch.setattr(sqs_trigger.s3, "head_object", lambda **kwargs: {"ContentLength": 32, "ContentType": "image/png"})
    monkeypatch.setattr(sqs_trigger.s3, "get_object", lambda **kwargs: {"Body": io.BytesIO(b"%PDF-1.7 fake")})
    updates = []
    _capture_rejection(monkeypatch, updates)
    monkeypatch.setattr(sqs_trigger.sfn, "start_execution", lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not start")))

    sqs_trigger._process_record(_s3_record())

    assert updates[0][2:4] == ("FAILED", "VALIDATION")


def test_missing_or_cross_tenant_job_cannot_start_processing(monkeypatch):
    monkeypatch.setattr(sqs_trigger, "UPLOADS_BUCKET", "uploads")
    monkeypatch.setattr(sqs_trigger, "get_job", lambda *args: None)
    monkeypatch.setattr(sqs_trigger.s3, "head_object", lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not inspect")))
    monkeypatch.setattr(sqs_trigger.sfn, "start_execution", lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not start")))

    sqs_trigger._process_record(_s3_record())


def test_valid_single_page_png_starts_processing(monkeypatch):
    monkeypatch.setattr(sqs_trigger, "UPLOADS_BUCKET", "uploads")
    monkeypatch.setattr(sqs_trigger, "get_job", lambda *args: _matching_job())
    monkeypatch.setattr(sqs_trigger.s3, "head_object", lambda **kwargs: {"ContentLength": 16, "ContentType": "image/png"})
    monkeypatch.setattr(sqs_trigger.s3, "get_object", lambda **kwargs: {"Body": io.BytesIO(b"\x89PNG\r\n\x1a\nvalid")})
    started = []
    monkeypatch.setattr(sqs_trigger.sfn, "start_execution", lambda **kwargs: started.append(kwargs) or {"executionArn": "arn:test"})
    job = _matching_job()
    monkeypatch.setattr(sqs_trigger, "get_job", lambda *args: job)
    def claim(job_id, tenant, invoice, key, version, execution_id, workflow_input):
        job.update(status="PROCESSING", stage="STARTING", object_version=version, execution_id=execution_id,
                   workflow_input=workflow_input, claimed_at=datetime.now(timezone.utc).isoformat())
        return True
    monkeypatch.setattr(sqs_trigger, "claim_processing_job", claim)

    sqs_trigger._process_record(_s3_record())

    assert started and json.loads(started[0]["input"])["tenant_id"] == "tenant-a"


def test_multi_page_pdf_is_rejected(monkeypatch):
    monkeypatch.setattr(sqs_trigger, "UPLOADS_BUCKET", "uploads")
    monkeypatch.setattr(sqs_trigger, "get_job", lambda *args: _matching_job("pdf"))
    monkeypatch.setattr(sqs_trigger.s3, "head_object", lambda **kwargs: {"ContentLength": 64, "ContentType": "application/pdf"})
    pdf = b"%PDF-1.7\n/Type /Page\n/Type /Page\n"
    monkeypatch.setattr(sqs_trigger.s3, "get_object", lambda **kwargs: {"Body": io.BytesIO(pdf)})
    updates = []
    _capture_rejection(monkeypatch, updates)
    monkeypatch.setattr(sqs_trigger.sfn, "start_execution", lambda **kwargs: (_ for _ in ()).throw(AssertionError("must not start")))

    sqs_trigger._process_record(_s3_record("invoices/tenant-a/inv_20261128_deadbeef.pdf"))

    assert updates[0][2:4] == ("FAILED", "VALIDATION")


@pytest.mark.parametrize("mime,limit", [("image/png", 3750000), ("image/jpeg", 3750000), ("application/pdf", 4500000)])
def test_nova_presigned_limits(monkeypatch, mime, limit):
    monkeypatch.setattr(upload, "OCR_PROVIDER", "bedrock_nova")
    monkeypatch.setattr(upload, "create_job", lambda *args: True)
    calls = []
    monkeypatch.setattr(upload.s3, "generate_presigned_post", lambda **kw: calls.append(kw) or {"url": "https://uploads", "fields": {}})
    event = _upload_event()
    event["body"] = json.dumps({"content_type": mime})
    assert upload.handler(event, None)["statusCode"] == 201
    assert ["content-length-range", 1, limit] in calls[0]["Conditions"]
    assert {"Content-Type": mime} in calls[0]["Conditions"]


@pytest.mark.parametrize("mime", ["image/tiff", "text/plain"])
def test_nova_rejects_unsupported_upload_before_job(monkeypatch, mime):
    monkeypatch.setattr(upload, "OCR_PROVIDER", "bedrock_nova")
    monkeypatch.setattr(upload, "create_job", lambda *a: pytest.fail("must not create job"))
    event = _upload_event()
    event["body"] = json.dumps({"content_type": mime})
    assert upload.handler(event, None)["statusCode"] == 400


@pytest.mark.parametrize("mime,ext,limit,signature", [
    ("image/png", "png", 3750000, b"\x89PNG\r\n\x1a\n"),
    ("image/jpeg", "jpg", 3750000, b"\xff\xd8\xff"),
    ("application/pdf", "pdf", 4500000, b"%PDF-1.7\n/Type /Page\n"),
])
def test_nova_sqs_size_boundary(monkeypatch, mime, ext, limit, signature):
    monkeypatch.setattr(sqs_trigger, "OCR_PROVIDER", "bedrock_nova")
    head = {"ContentLength": limit, "ContentType": mime}
    monkeypatch.setattr(sqs_trigger.s3, "head_object", lambda **kw: head)
    monkeypatch.setattr(sqs_trigger.s3, "get_object", lambda **kw: {"Body": io.BytesIO(signature)})
    sqs_trigger._validate_uploaded_object("uploads", "file." + ext, mime, "version-1")
    head["ContentLength"] += 1
    with pytest.raises(sqs_trigger.UploadValidationError):
        sqs_trigger._validate_uploaded_object("uploads", "file." + ext, mime, "version-1")
    head["ContentLength"] = 0
    with pytest.raises(sqs_trigger.UploadValidationError):
        sqs_trigger._validate_uploaded_object("uploads", "file." + ext, mime, "version-1")


def test_nova_sqs_rejects_tiff_without_read(monkeypatch):
    monkeypatch.setattr(sqs_trigger, "OCR_PROVIDER", "bedrock_nova")
    monkeypatch.setattr(sqs_trigger.s3, "head_object", lambda **kw: pytest.fail("must not read"))
    with pytest.raises(sqs_trigger.UploadValidationError):
        sqs_trigger._validate_uploaded_object("uploads", "file.tiff", "image/tiff", "version-1")


def test_unknown_provider_fails_closed(monkeypatch):
    for mod in (upload, sqs_trigger):
        monkeypatch.setattr(mod, "OCR_PROVIDER", "unknown")
        assert mod.upload_limit("image/png") == 0
