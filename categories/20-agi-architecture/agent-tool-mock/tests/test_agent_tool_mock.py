"""Unit tests for agent-tool-mock plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    assert_expectations,
    coverage_report,
    handle_tool_call,
    simulate_calls,
    validate_fixtures,
)
from src.agent_tool_mock import main


def _fixtures() -> list[dict]:
    return [
        {"id": "fx_flaky", "tool": "fetch", "match": {"kind": "flaky"}, "fail_on_calls": [1], "responses": [{"ok": True}], "latency_ms": 50},
        {"id": "fx_search", "tool": "search", "match": {"q": {"$op": "contains", "value": "ai"}}, "response": {"hits": 3}, "latency_ms": 20},
        {"id": "fx_unused", "tool": "archive", "response": {"done": True}},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-tool-mock"
    assert {t["name"] for t in TOOL_SPEC} == {
        "simulate_calls",
        "validate_fixtures",
        "assert_expectations",
        "coverage_report",
    }


def test_validate_fixtures_clean_and_defects():
    assert validate_fixtures(_fixtures())["valid"] is True
    bad = validate_fixtures([{"id": "d1", "tool": "x"}, {"id": "d1", "tool": "x", "response": 1}, {"id": "d2", "tool": "x", "response": 2}])
    assert bad["valid"] is False
    codes = {i["code"] for i in bad["issues"]}
    assert "DUPLICATE_FIXTURE_ID" in codes
    assert "MISSING_OUTCOME" in codes
    assert "SHADOWED_DEFAULT" in codes


def test_simulate_calls_fault_injection_and_sequences():
    calls = [
        {"tool": "fetch", "args": {"kind": "flaky"}},
        {"tool": "fetch", "args": {"kind": "flaky"}},
        {"tool": "search", "args": {"q": "ai agents"}},
    ]
    sim = simulate_calls(_fixtures(), calls)
    assert sim["error_count"] == 1
    assert sim["trace"][0]["status"] == "error"
    assert sim["trace"][1]["response"] == {"ok": True}
    assert sim["trace"][2]["response"] == {"hits": 3}
    assert sim["total_latency_ms"] == 120


def test_simulate_calls_strict_unmatched():
    with pytest.raises(ValueError, match="Unmatched"):
        simulate_calls(_fixtures(), [{"tool": "unknown", "args": {}}], strict_unmatched=True)


def test_assert_expectations():
    sim = simulate_calls(_fixtures(), [{"tool": "search", "args": {"q": "ai"}}])
    ok = assert_expectations(sim, {"max_errors": 0, "expected_tool_counts": {"search": 1}, "must_hit_fixtures": ["fx_search"]})
    assert ok["passed"] is True
    fail = assert_expectations(sim, {"must_hit_fixtures": ["fx_unused"]})
    assert fail["passed"] is False


def test_coverage_report():
    sim = simulate_calls(_fixtures(), [{"tool": "search", "args": {"q": "ai"}}])
    cov = coverage_report(_fixtures(), sim)
    assert cov["covered_count"] == 1
    assert set(cov["unused_fixture_ids"]) == {"fx_flaky", "fx_unused"}


def test_handle_tool_call_and_errors():
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    res = handle_tool_call("validate_fixtures", {"fixtures": _fixtures()})
    assert res["valid"] is True


def test_cli_list_tools_and_invoke(capsys):
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"fixtures": _fixtures(), "calls": [{"tool": "search", "args": {"q": "ai"}}]})
    assert main(["--tool", "simulate_calls", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["call_count"] == 1
