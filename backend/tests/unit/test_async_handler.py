"""Test the gated entry points and bounded single-page adapter."""
import importlib.util
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

ROOT = Path(__file__).resolve().parents[2] / "lambdas"
sys.path.insert(0, str(ROOT / "ocr"))
sys.path.insert(0, str(ROOT))
from expense_results import ExpenseResultError


@pytest.fixture
def module(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_EC2_METADATA_DISABLED", "true")
    spec = importlib.util.spec_from_file_location("pilot_async_handler", ROOT / "ocr" / "async_handler.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    for k,v in {"BUCKET":"uploads", "TOPIC":"topic", "ROLE":"role"}.items():
        monkeypatch.setattr(mod,k,v)
    for k in ("jobs_table", "textract", "update_job_status", "begin_async_ocr", "completion_state", "collect_owned_pages", "record_completion"):
        monkeypatch.setattr(mod,k,Mock())
    return mod


def event():
    return {"bucket":"uploads", "s3_key":"invoices/t/inv_20261129_abcdef12.pdf", "tenant_id":"t", "invoice_id":"inv_20261129_abcdef12", "job_id":"job_inv_20261129_abcdef12", "object_version":"v1", "execution_id":"a"*64}


def pages():
    return {"page_count":1, "review_required":False,
        "expense_pages":[{"summary_fields":[{"Type":{"Text":"TOTAL"}, "ValueDetection":{"Text":"100"}}], "line_item_groups":[]}],
        "page_text":[{"page_number":1,"lines":[{"text":"Total 100"}]}]}


def test_start_uses_existing_stage_and_preserves_input(module):
    e=event(); assert module.start(e,None)==e
    module.update_job_status.assert_called_once_with(e["job_id"],"t","PROCESSING","OCR",execution_id=e["execution_id"])
    module.begin_async_ocr.assert_called_once_with(module.jobs_table,module.textract,e,bucket="uploads",topic_arn="topic",role_arn="role")


@pytest.mark.parametrize("change", [{"bucket":"other"},{"s3_key":"x.png"}])
def test_start_refuses_wrong_input(module,change):
    with pytest.raises(ExpenseResultError): module.start(dict(event(),**change),None)
    module.update_job_status.assert_not_called()
    module.begin_async_ocr.assert_not_called()


def test_start_does_not_call_textract_if_fence_fails(module):
    module.update_job_status.side_effect=RuntimeError("fence")
    with pytest.raises(RuntimeError): module.start(event(),None)
    module.begin_async_ocr.assert_not_called()


@pytest.mark.parametrize("state", ["WAITING","SUCCEEDED","FAILED"])
def test_status_is_small(module,state):
    module.completion_state.return_value=state
    assert module.status(event(),None)=={"state":state}


def test_collect_preserves_identity_and_removes_control_state(module):
    module.collect_owned_pages.return_value=pages()
    ctx=Mock(); ctx.get_remaining_time_in_millis.return_value=100000
    e=dict(event(),ocr_completion={"state":"SUCCEEDED"})
    result=module.collect(e,ctx)
    assert "ocr_completion" not in result
    assert result["execution_id"]==e["execution_id"] and result["object_version"]=="v1"
    assert result["ocr_data"]["total_amount"]=="100"
    assert result["ocr_data"]["text_lines"]==["Total 100"]


@pytest.mark.parametrize("change", [{"page_count":2},{"review_required":True},{"expense_pages":[]}])
def test_ambiguous_results_do_not_proceed(module,change):
    with pytest.raises(ExpenseResultError): module._bounded_output(event(),dict(pages(),**change),0)


def test_oversize_result_rejected(module):
    p=pages(); p["page_text"][0]["lines"][0]["text"]="x"*50000
    with pytest.raises(ExpenseResultError,match="payload"): module._bounded_output(event(),p,0)


def test_empty_text_rejected(module):
    p=pages(); p["page_text"][0]["lines"]=[]
    with pytest.raises(ExpenseResultError,match="evidence"): module._bounded_output(event(),p,0)


def test_collection_time_guard(module):
    ctx=Mock(); ctx.get_remaining_time_in_millis.return_value=1000
    def collect(*args,**kwargs): kwargs["before_request"]()
    module.collect_owned_pages.side_effect=collect
    with pytest.raises(ExpenseResultError,match="time"): module.collect(event(),ctx)


def test_completion_partial_batch_failure(module):
    module.record_completion.side_effect=[True,RuntimeError("early"),False]
    records=[{"messageId":i} for i in ("ok","retry","duplicate")]
    assert module.completion({"Records":records},None)=={"batchItemFailures":[{"itemIdentifier":"retry"}]}
