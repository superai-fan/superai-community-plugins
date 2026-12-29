"""Tests for tool-arg-fuzz-qa plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import tool_arg_fuzz_qa as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}

_SAMPLE_SPEC = {
    "name": "query_items",
    "inputSchema": {
        "type": "object",
        "properties": {
            "q": {"type": "string", "minLength": 1},
            "limit": {"type": "integer", "minimum": 1, "maximum": 50},
            "mode": {"type": "string", "enum": ["fast", "exact"]},
        },
        "required": ["q", "limit"],
        "additionalProperties": False,
    },
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-tool-arg-fuzz-qa"
    assert manifest["slug"] == "tool-arg-fuzz-qa"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/tool-arg-fuzz-qa"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_generate_cases_for_tool_covers_categories() -> None:
    res = mod.generate_cases_for_tool(_SAMPLE_SPEC)
    cats = set(res["category_counts"].keys())
    assert {
        "valid_baseline", "missing_required", "wrong_type",
        "enum_invalid", "range_edge", "length_edge", "unexpected_property",
    } <= cats
    assert res["case_count"] >= 10


def test_generate_suite_multiple_tools() -> None:
    other = {"name": "ping", "inputSchema": {"type": "object", "properties": {"target": {"type": "string"}}, "required": ["target"]}}
    suite = mod.generate_suite([_SAMPLE_SPEC, other])
    assert suite["tool_count"] == 2
    assert suite["total_cases"] > 12


def test_evaluate_compliance_scoring() -> None:
    cases = [
        {"case_id": "c1", "expect_ok": True},
        {"case_id": "c2", "expect_ok": False},
        {"case_id": "c3", "expect_ok": False},
    ]
    outcomes = [
        {"case_id": "c1", "ok": True},
        {"case_id": "c2", "ok": False},
        {"case_id": "c3", "ok": True},
    ]
    rep = mod.evaluate_compliance(cases, outcomes)
    assert rep["passed"] == 2
    assert rep["failed_count"] == 1
    assert rep["failures"][0]["reason"] == "accepted_invalid_input"


def test_evaluate_compliance_flags_exception() -> None:
    cases = [{"case_id": "c1", "expect_ok": False}]
    outcomes = [{"case_id": "c1", "ok": False, "exception": "KeyError"}]
    rep = mod.evaluate_compliance(cases, outcomes)
    assert rep["passed"] == 0
    assert rep["failures"][0]["reason"] == "unhandled_exception"


def test_summarize_coverage() -> None:
    cov = mod.summarize_coverage([_SAMPLE_SPEC])
    assert cov["total_parameters"] == 3
    assert cov["required_parameters"] == 2
    assert cov["constrained_parameters"] == 3
    assert cov["constraint_ratio"] == 1.0


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("summarize_coverage", {"tools": [_SAMPLE_SPEC]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("generate_cases_for_tool", {"tool_spec": {}})["ok"] is False
    assert mod.handle_tool("generate_suite", {"tools": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"tool_spec": _SAMPLE_SPEC})
    assert mod.main(["--tool", "generate_cases_for_tool", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["case_count"] >= 10
