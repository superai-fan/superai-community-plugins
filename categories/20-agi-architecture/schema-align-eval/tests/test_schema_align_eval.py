"""Unit tests for schema-align-eval plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_models,
    grade_conformance,
    handle_tool_call,
    profile_field_errors,
    summarize_schema_strictness,
)
from src.schema_align_eval import main


def _schema() -> dict:
    return {
        "type": "object",
        "required": ["verdict", "score"],
        "properties": {
            "verdict": {"type": "string", "enum": ["pass", "fail"]},
            "score": {"type": "number", "minimum": 0.0, "maximum": 1.0},
            "note": {"type": "string", "minLength": 2},
        },
        "additionalProperties": False,
    }


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-schema-align-eval"
    assert {t["name"] for t in TOOL_SPEC} == {
        "grade_conformance",
        "compare_models",
        "profile_field_errors",
        "summarize_schema_strictness",
    }


def test_grade_conformance_metrics_and_taxonomy():
    outs = [
        {"id": "1", "raw": json.dumps({"verdict": "pass", "score": 0.9, "note": "ok"})},
        {"id": "2", "raw": json.dumps({"verdict": "maybe", "score": 1.5, "extra": 1})},
        {"id": "3", "raw": "{broken"},
    ]
    report = grade_conformance(_schema(), outs)
    assert report["passed_count"] == 1
    assert report["parse_failure_count"] == 1
    assert report["error_taxonomy"]["JSON_PARSE_ERROR"] == 1
    assert report["error_taxonomy"]["ENUM_VIOLATION"] == 1
    assert report["error_taxonomy"]["ABOVE_MAXIMUM"] == 1
    assert report["error_taxonomy"]["ADDITIONAL_PROPERTY"] == 1


def test_compare_models_ranks_winner():
    good = [{"id": "1", "data": {"verdict": "pass", "score": 0.8}}]
    weak = [{"id": "1", "data": {"verdict": "unknown", "score": 5.0}}]
    res = compare_models(_schema(), {"model_a": weak, "model_b": good})
    assert res["winner"] == "model_b"


def test_profile_field_errors():
    outs = [
        {"id": "1", "data": {"verdict": "bad", "score": 0.5}},
        {"id": "2", "data": {"verdict": "bad", "score": 0.5}},
    ]
    rep = grade_conformance(_schema(), outs)
    prof = profile_field_errors(rep)
    assert prof["fields"][0]["field"] == "$.verdict"
    assert prof["fields"][0]["error_count"] == 2


def test_summarize_schema_strictness():
    info = summarize_schema_strictness(_schema())
    assert info["additional_properties_closed"] is True
    assert info["constrained_property_ratio"] == 1.0
    assert info["strictness_score"] >= 80


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="non-empty"):
        grade_conformance(_schema(), [])
    res = handle_tool_call("summarize_schema_strictness", {"schema": _schema()})
    assert res["property_count"] == 3


def test_grade_conformance_all_passing():
    outs = [{"id": "1", "data": {"verdict": "fail", "score": 0.1}}]
    res = grade_conformance(_schema(), outs)
    assert res["conformance_rate"] == 1.0
    assert res["field_f1"] == 1.0


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"schema": _schema(), "outputs": [{"id": "1", "data": {"verdict": "pass", "score": 0.7}}]})
    assert main(["--tool", "grade_conformance", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed_count"] == 1
