"""Synchronous OCR cost and failure guards; all provider calls mocked."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest
from botocore.exceptions import ClientError, ReadTimeoutError

ROOT = Path(__file__).resolve().parents[2] / "lambdas"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "ocr"))


@pytest.fixture
def module(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    spec = importlib.util.spec_from_file_location("resilience_sync_handler", ROOT / "ocr" / "handler.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "update_job_status", Mock())
    return mod


@pytest.fixture
def event():
    return {"bucket": "uploads", "s3_key": "invoices/t/inv_20261129_abcdef12.png",
            "tenant_id": "t", "invoice_id": "inv_20261129_abcdef12",
            "job_id": "job_inv_20261129_abcdef12", "object_version": "v1", "execution_id": "a" * 64}


def evidence(value="100", text="Total 100"):
    return {"ExpenseDocuments": [{"SummaryFields": [{"Type": {"Text": "TOTAL"},
            "ValueDetection": {"Text": value, "Confidence": 50}}], "LineItemGroups": [],
            "Blocks": [{"BlockType": "LINE", "Text": text}]}]}


def test_single_provider_attempt(module):
    config = module.textract.meta.config
    assert config.retries["total_max_attempts"] == 1
    assert config.connect_timeout == 3 and config.read_timeout == 35


@pytest.mark.parametrize("code", ["ThrottlingException", "ProvisionedThroughputExceededException"])
def test_explicit_throttle(module, event, monkeypatch, code, capsys):
    client = Mock()
    client.analyze_expense.side_effect = ClientError({"Error": {"Code": code, "Message": "private"}}, "AnalyzeExpense")
    monkeypatch.setattr(module, "textract", client)
    with pytest.raises(module.OCRThrottled, match="rate limit") as error:
        module.handler(event, None)
    assert error.value.__suppress_context__
    assert "private" not in capsys.readouterr().out
    client.analyze_expense.assert_called_once()


@pytest.mark.parametrize("code", ["AccessDeniedException", "BadDocumentException", "UnsupportedDocumentException",
                                 "InternalServerError", "InvalidS3ObjectException", "UnknownError"])
def test_other_provider_errors_are_not_throttles(module, event, monkeypatch, code, capsys):
    client = Mock()
    client.analyze_expense.side_effect = ClientError({"Error": {"Code": code, "Message": "private"}}, "AnalyzeExpense")
    monkeypatch.setattr(module, "textract", client)
    with pytest.raises(module.OCRError, match="analysis failed") as error:
        module.handler(event, None)
    assert type(error.value) is module.OCRError
    assert "private" not in capsys.readouterr().out
    client.analyze_expense.assert_called_once()


def test_ambiguous_timeout(module, event, monkeypatch):
    client = Mock()
    client.analyze_expense.side_effect = ReadTimeoutError(endpoint_url="https://example.invalid")
    monkeypatch.setattr(module, "textract", client)
    with pytest.raises(module.OCRError, match="transport failure") as error:
        module.handler(event, None)
    assert type(error.value) is module.OCRError
    client.analyze_expense.assert_called_once()


@pytest.mark.parametrize("response", [None, {}, {"ExpenseDocuments": []},
    {"ExpenseDocuments": [None]}, {"ExpenseDocuments": [{}, {}]}])
def test_empty_or_ambiguous_documents(module, event, monkeypatch, response):
    client = Mock(); client.analyze_expense.return_value = response
    monkeypatch.setattr(module, "textract", client)
    with pytest.raises(module.OCRError, match="exactly one"):
        module.handler(event, None)


@pytest.mark.parametrize("response", [evidence(value=" "), evidence(text=" "), {"ExpenseDocuments": [{}]}])
def test_unusable_extraction(module, event, monkeypatch, response):
    client = Mock(); client.analyze_expense.return_value = response
    monkeypatch.setattr(module, "textract", client)
    with pytest.raises(module.OCRError, match="Insufficient invoice evidence"):
        module.handler(event, None)


def test_malformed_result(module, event, monkeypatch):
    client = Mock(); client.analyze_expense.return_value = {"ExpenseDocuments": [{"SummaryFields": [None]}]}
    monkeypatch.setattr(module, "textract", client)
    with pytest.raises(module.OCRError, match="structure"):
        module.handler(event, None)


def test_low_confidence_usable_result_preserved(module, event, monkeypatch, capsys):
    client = Mock(); client.analyze_expense.return_value = evidence()
    monkeypatch.setattr(module, "textract", client)
    out = module.handler(event, None)
    assert out["ocr_data"]["total_amount"] == "100"
    assert out["ocr_data"]["ocr_confidence"]["summary"]["total_amount"]["value_bps"] == 5000
    assert client.analyze_expense.call_args.kwargs["Document"]["S3Object"]["Version"] == "v1"
    assert event["s3_key"] not in capsys.readouterr().out


def test_deadline_guard(module, event, monkeypatch):
    client = Mock(); monkeypatch.setattr(module, "textract", client)
    context = Mock(); context.get_remaining_time_in_millis.return_value = 44000
    with pytest.raises(module.OCRError, match="Insufficient synchronous OCR time"):
        module.handler(event, context)
    client.analyze_expense.assert_not_called()


def test_ownership_guard(module, event, monkeypatch):
    client = Mock(); monkeypatch.setattr(module, "textract", client)
    module.update_job_status.side_effect = RuntimeError("fence")
    with pytest.raises(RuntimeError, match="fence"):
        module.handler(event, None)
    client.analyze_expense.assert_not_called()
