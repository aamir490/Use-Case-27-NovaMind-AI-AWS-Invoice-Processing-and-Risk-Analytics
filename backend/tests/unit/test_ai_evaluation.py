"""Offline regression corpus for prompt boundaries and response contract."""
import importlib.util
import json
import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2] / "lambdas"
FIXTURE = Path(__file__).with_name("ai_evaluation_fixture.json")


@pytest.fixture(scope="module")
def modules():
    os.environ.setdefault("AWS_ACCESS_KEY_ID", "testing")
    os.environ.setdefault("AWS_SECRET_ACCESS_KEY", "testing")
    os.environ.setdefault("AWS_DEFAULT_REGION", "us-east-1")
    os.environ.setdefault("AWS_EC2_METADATA_DISABLED", "true")
    sys.path[:0] = [str(ROOT), str(ROOT / "ai_analysis")]
    spec = importlib.util.spec_from_file_location("offline_eval_ai", ROOT / "ai_analysis" / "handler.py")
    ai = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ai)
    prompt_spec = importlib.util.spec_from_file_location("offline_eval_prompt", ROOT / "ai_analysis" / "prompt_builder.py")
    prompt = importlib.util.module_from_spec(prompt_spec)
    prompt_spec.loader.exec_module(prompt)
    return ai, prompt


def test_offline_ai_evaluation_corpus(modules):
    ai, prompt = modules
    for case in json.loads(FIXTURE.read_text(encoding="utf-8")):
        evidence = case["evidence"]
        message = prompt.build_analysis_prompt(evidence["raw_text_lines"], evidence)
        assert json.loads(message)["raw_text_lines"] == evidence["raw_text_lines"]
        raw = json.dumps(case["response"])
        if case["accepted"]:
            assert ai._parse_json_response(raw)["summary"] == case["response"]["summary"]
        else:
            with pytest.raises(ai.AIAnalysisError):
                ai._parse_json_response(raw)
