"""Bounded provider calls, completion validation, and safe retry classification."""
import importlib.util
import io
import json
from pathlib import Path
from unittest.mock import Mock
from botocore.exceptions import ClientError, ReadTimeoutError, EndpointConnectionError
import pytest

ROOT = Path(__file__).resolve().parents[2] / "lambdas"

@pytest.fixture
def ai(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    monkeypatch.syspath_prepend(str(ROOT / "ai_analysis"))
    spec = importlib.util.spec_from_file_location("reliable_ai_handler", ROOT / "ai_analysis" / "handler.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(mod, "update_job_status", Mock())
    return mod


def envelope():
    return {"stopReason":"end_turn", "output":{"message":{"role":"assistant", "content":[{"text":"{}"}]}},
            "usage":{"inputTokens":100,"outputTokens":20,"totalTokens":120}}


def provider(ai, monkeypatch, value):
    stream = io.BytesIO(value if isinstance(value, bytes) else json.dumps(value).encode())
    invoke = Mock(return_value={"body":stream})
    monkeypatch.setattr(ai.bedrock_runtime, "invoke_model", invoke)
    return invoke, stream


def test_success_and_usage(ai, monkeypatch, capsys):
    invoke, stream = provider(ai, monkeypatch, envelope())
    assert ai._invoke_once("private evidence") == "{}"
    invoke.assert_called_once()
    assert stream.closed
    request = invoke.call_args.kwargs
    assert request["contentType"] == request["accept"] == "application/json"
    assert json.loads(request["body"])["inferenceConfig"]["maxTokens"] == 1500
    logs = capsys.readouterr().out
    assert '"total_tokens": 120' in logs and "private evidence" not in logs


def test_client_config(ai):
    config = ai.bedrock_runtime.meta.config
    assert config.retries["total_max_attempts"] == 1
    assert config.connect_timeout == 3 and config.read_timeout == 35


@pytest.mark.parametrize("reason", ["max_tokens","content_filtered","malformed_model_output","tool_use","stop_sequence",None])
def test_incomplete_stop(ai, monkeypatch, reason):
    value = envelope(); value["stopReason"] = reason
    invoke, stream = provider(ai, monkeypatch, value)
    with pytest.raises(ai.AIAnalysisError): ai._invoke_once("data")
    invoke.assert_called_once(); assert stream.closed


@pytest.mark.parametrize("content", [[], [{"text":"{}"},{"text":"{}"}], [{"toolUse":{}}], [{"text":None}], [{"text":"{}","extra":1}], {}])
def test_bad_content(ai, monkeypatch, content):
    value = envelope(); value["output"]["message"]["content"] = content
    invoke, stream = provider(ai, monkeypatch, value)
    with pytest.raises(ai.AIAnalysisError): ai._invoke_once("data")
    invoke.assert_called_once(); assert stream.closed


@pytest.mark.parametrize("raw", [b"{", b"[]", b"x"*65537, b'{"stopReason":"end_turn","stopReason":"end_turn"}', b'{"x":NaN}', b'{"output":null,"stopReason":"end_turn"}'], ids=["invalid-json", "array", "oversized-envelope", "duplicate-key", "nonfinite", "null-output"])
def test_bad_envelope(ai, monkeypatch, raw):
    invoke, stream = provider(ai, monkeypatch, raw)
    with pytest.raises(ai.AIAnalysisError, match="^Bedrock response unavailable or incomplete$"): ai._invoke_once("data")
    invoke.assert_called_once(); assert stream.closed


@pytest.mark.parametrize("code,message,retry", [("ThrottlingException","Rate exceeded",True), ("ThrottlingException","Daily tokens per day exceeded",False), ("ServiceUnavailableException","private",False), ("ModelTimeoutException","private",False), ("AccessDeniedException","private",False), ("ModelNotReadyException","private",False)])
def test_provider_errors(ai, monkeypatch, code, message, retry):
    invoke = Mock(side_effect=ClientError({"Error":{"Code":code,"Message":message}}, "InvokeModel"))
    monkeypatch.setattr(ai.bedrock_runtime,"invoke_model",invoke)
    with pytest.raises(ai.AIAnalysisError) as exc: ai._invoke_once("data")
    assert isinstance(exc.value, ai.AIThrottled) == retry
    assert "private" not in str(exc.value) and exc.value.__suppress_context__
    invoke.assert_called_once()


@pytest.mark.parametrize("exception", [ReadTimeoutError(endpoint_url="https://private"),EndpointConnectionError(endpoint_url="https://private")])
def test_network_error(ai, monkeypatch, exception):
    invoke = Mock(side_effect=exception)
    monkeypatch.setattr(ai.bedrock_runtime,"invoke_model",invoke)
    with pytest.raises(ai.AIAnalysisError) as exc: ai._invoke_once("data")
    assert type(exc.value) is ai.AIAnalysisError
    assert "private" not in str(exc.value)
    invoke.assert_called_once()


def event():
    return {"invoice_id":"inv","tenant_id":"tenant","job_id":"job","execution_id":"exec","ocr_data":{}}


def test_remaining_time(ai, monkeypatch):
    invoke = Mock(); monkeypatch.setattr(ai,"_invoke_once",invoke)
    context = Mock(); context.get_remaining_time_in_millis.return_value = 44999
    with pytest.raises(ai.AIAnalysisError, match="^AI analysis failed$"): ai.handler(event(), context)
    invoke.assert_not_called()


def test_handler_propagates_throttle(ai, monkeypatch):
    invoke = Mock(side_effect=ai.AIThrottled("Bedrock request throttled"))
    monkeypatch.setattr(ai,"_invoke_once",invoke)
    with pytest.raises(ai.AIThrottled): ai.handler(event(), None)
    invoke.assert_called_once()


@pytest.mark.parametrize("usage", [None, {"inputTokens":True,"outputTokens":1,"totalTokens":2}, {"inputTokens":1,"outputTokens":1,"totalTokens":3}])
def test_invalid_usage_never_fabricates_counts(ai, monkeypatch, capsys, usage):
    value = envelope(); value["usage"] = usage
    provider(ai, monkeypatch, value)
    assert ai._invoke_once("data") == "{}"
    logs = capsys.readouterr().out
    assert "usage unavailable or invalid" in logs and "total_tokens" not in logs


def test_invalid_optional_commentary_can_degrade_with_core_ocr(ai, monkeypatch):
    invoke = Mock(return_value="{}")
    monkeypatch.setattr(ai, "_invoke_once", invoke)
    payload = event()
    payload["ocr_data"] = {"invoice_number": "TEST-001", "vendor_name": "Synthetic Vendor",
                           "total_amount": "100", "ocr_confidence": {"expense_document_count": 1}}
    result = ai.handler(payload, None)
    assert result["ocr_data"] == payload["ocr_data"]
    assert result["ai_result"]["analysis_status"] == "UNAVAILABLE"
    assert result["ai_result"]["anomalies"] == []
    assert result["ai_result"]["summary"] == ""
    invoke.assert_called_once()


def test_invalid_commentary_without_core_ocr_fails(ai, monkeypatch):
    monkeypatch.setattr(ai, "_invoke_once", Mock(return_value="{}"))
    with pytest.raises(ai.AIAnalysisError, match="^AI analysis failed$"):
        ai.handler(event(), None)


def test_wrong_role(ai, monkeypatch):
    value = envelope(); value["output"]["message"]["role"] = "user"
    provider(ai, monkeypatch, value)
    with pytest.raises(ai.AIAnalysisError): ai._invoke_once("data")
