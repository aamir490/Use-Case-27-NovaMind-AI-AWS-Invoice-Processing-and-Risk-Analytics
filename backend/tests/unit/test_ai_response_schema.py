"""Strict local AI response validation; no real provider calls."""
import importlib.util
import json
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[2] / "lambdas"


@pytest.fixture
def ai(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT))
    monkeypatch.syspath_prepend(str(ROOT / "ai_analysis"))
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    spec = importlib.util.spec_from_file_location("strict_ai_handler", ROOT / "ai_analysis" / "handler.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "update_job_status", Mock())
    return module


def valid():
    return {"anomalies": [{"type": "OTHER", "severity": "LOW", "description": "Check the invoice.", "field": None}],
            "summary": "One possible issue.", "confidence": 0.9}


def reject(ai, raw):
    with pytest.raises(ai.AIAnalysisError, match="^AI response failed schema validation$") as exc:
        ai._parse_json_response(raw)
    assert exc.value.__suppress_context__


@pytest.mark.parametrize("confidence", [0, 1, 0.75])
def test_valid_response(ai, confidence):
    value = valid(); value["confidence"] = confidence
    output = ai._parse_json_response(json.dumps(value))
    assert output == value and type(output["confidence"]) is float
    json.dumps(output, allow_nan=False)


def test_valid_empty_anomalies(ai):
    value = {"anomalies": [], "summary": "No anomalies detected.", "confidence": 0.8}
    assert ai._parse_json_response(json.dumps(value)) == value


@pytest.mark.parametrize("kind", ["MATH_ERROR", "DATE_INCONSISTENCY", "UNUSUAL_PRICE", "NON_STANDARD_FORMAT",
                                  "TAX_IRREGULARITY", "DUPLICATE_ITEM", "MISSING_FIELD", "OTHER"])
def test_known_anomaly_types(ai, kind):
    value = valid(); value["anomalies"][0]["type"] = kind
    assert ai._parse_json_response(json.dumps(value))["anomalies"][0]["type"] == kind


@pytest.mark.parametrize("raw", [None, [], "", "[]", "null", "{", "```json\n{}\n```", "prefix {}", "{} suffix", "{} {}",
                                 '{"anomalies":[],"summary":"x","confidence":0,"confidence":1}',
                                 '{"anomalies":[{"type":"OTHER","type":"MATH_ERROR","severity":"LOW","description":"x","field":null}],"summary":"x","confidence":1}',
                                 '{"anomalies":[],"summary":"x","confidence":NaN}',
                                 '{"anomalies":[],"summary":"x","confidence":Infinity}',
                                 '{"anomalies":[],"summary":"x","confidence":-1e-999}',
                                 '[' * 2000 + ']' * 2000])
def test_invalid_raw_json(ai, raw):
    reject(ai, raw)


@pytest.mark.parametrize("key", ["anomalies", "summary", "confidence"])
def test_required_root_keys(ai, key):
    value = valid(); del value[key]; reject(ai, json.dumps(value))


def test_extra_root_key(ai):
    value = valid(); value["risk_score"] = 0; reject(ai, json.dumps(value))


@pytest.mark.parametrize("confidence", [True, False, "0.9", None, -0.01, 1.01, {}, []])
def test_confidence_type_and_range(ai, confidence):
    value = valid(); value["confidence"] = confidence; reject(ai, json.dumps(value))


@pytest.mark.parametrize("key,value", [("type", "UNKNOWN"), ("type", []), ("severity", "critical"),
    ("severity", {}), ("description", ""), ("description", " " * 10), ("description", "x" * 101),
    ("description", "x\x00"), ("description", "\ud800"), ("description", 3),
    ("field", ""), ("field", "x" * 161), ("field", 3)])
def test_anomaly_field_constraints(ai, key, value):
    obj = valid(); obj["anomalies"][0][key] = value; reject(ai, json.dumps(obj))


@pytest.mark.parametrize("key", ["type", "severity", "description", "field"])
def test_anomaly_required_fields(ai, key):
    obj = valid(); del obj["anomalies"][0][key]; reject(ai, json.dumps(obj))


def test_extra_anomaly_key(ai):
    obj = valid(); obj["anomalies"][0]["weight"] = 100; reject(ai, json.dumps(obj))


@pytest.mark.parametrize("summary", [None, " ", "x" * 1001, "x\n", 1])
def test_summary_constraints(ai, summary):
    obj = valid(); obj["summary"] = summary; reject(ai, json.dumps(obj))


@pytest.mark.parametrize("anomalies", [{}, None, [None], ["OTHER"], [valid()["anomalies"][0]] * 33])
def test_anomaly_list_constraints(ai, anomalies):
    obj = valid(); obj["anomalies"] = anomalies; reject(ai, json.dumps(obj))


def test_response_byte_limit(ai):
    obj = valid(); obj["anomalies"] = [{"type":"OTHER", "severity":"LOW", "description":"界" * 100,
                                       "field":"界" * 160}] * 32
    reject(ai, json.dumps(obj, ensure_ascii=False))


def test_exact_text_boundaries(ai):
    obj = valid(); obj["summary"] = "x" * 1000
    obj["anomalies"][0].update(description="x" * 100, field="x" * 160)
    assert ai._parse_json_response(json.dumps(obj)) == obj


def test_handler_valid_result(ai, monkeypatch):
    monkeypatch.setattr(ai, "_invoke_once", Mock(return_value=json.dumps(valid())))
    event = {"invoice_id":"inv", "tenant_id":"tenant", "job_id":"job", "execution_id":"exec", "ocr_data":{}}
    out = ai.handler(event, None)
    assert out["ai_result"]["summary"] == ""
    assert out["ai_result"]["analysis_status"] == "AVAILABLE"
    assert out["ai_result"]["ai_time_ms"] >= 0
    assert out["execution_id"] == "exec"


def test_handler_invalid_optional_commentary_preserves_deterministic_pipeline(ai, monkeypatch, capsys):
    monkeypatch.setattr(ai, "_invoke_once", Mock(return_value="private invoice content"))
    event = {"invoice_id":"inv", "tenant_id":"tenant", "job_id":"job", "execution_id":"exec", "ocr_data":{}}
    # Phase18H3C: valid synthetic OCR evidence
    event["ocr_data"] = {
        **event.get("ocr_data", {}),
        "invoice_number": "TEST-001",
        "vendor_name": "Synthetic Vendor",
        "total_amount": "100",
        "ocr_confidence": {
            **(event.get("ocr_data", {}).get("ocr_confidence") or {}),
            "expense_document_count": 1,
        },
    }
    out = ai.handler(event, None)
    assert out["ai_result"]["analysis_status"] == "UNAVAILABLE"
    assert out["ai_result"]["anomalies"] == []
    assert "private invoice content" not in capsys.readouterr().out


def test_unsupported_claims_and_model_summary_are_not_displayed(ai, monkeypatch):
    value = valid()
    value["anomalies"] = [{"type":"OTHER", "severity":"HIGH", "description":"Unusual market price", "field":"price"}]
    value["summary"] = "The price is unusual and the tax is invalid."
    monkeypatch.setattr(ai, "_invoke_once", Mock(return_value=json.dumps(value)))
    event = {"invoice_id":"inv", "tenant_id":"tenant", "job_id":"job", "execution_id":"exec", "ocr_data":{}}
    out = ai.handler(event, None)["ai_result"]
    assert out["anomalies"] == [] and out["summary"] == ""


def test_irrelevant_optional_field_warning_is_suppressed(ai, monkeypatch):
    value = valid(); value["anomalies"][0].update(type="MISSING_FIELD", field="due_date")
    monkeypatch.setattr(ai, "_invoke_once", Mock(return_value=json.dumps(value)))
    event = {"invoice_id":"inv", "tenant_id":"tenant", "job_id":"job", "execution_id":"exec", "ocr_data":{}}
    assert ai.handler(event, None)["ai_result"]["anomalies"] == []
