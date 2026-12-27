"""Tests for agent-tool-sandbox plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import agent_tool_sandbox as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-agent-tool-sandbox"
    assert manifest["slug"] == "agent-tool-sandbox"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/agent-tool-sandbox"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_replay_sandbox_happy_path() -> None:
    calls = [
        {"tool": "search", "args": {"q": "policy"}},
        {"tool": "read_doc", "args": {"id": "d1"}},
    ]
    fixtures = [
        {"tool": "search", "match_args": {"q": "policy"}, "response": {"ids": ["d1"]}, "latency_ms": 50},
        {"tool": "read_doc", "response": {"text": "content"}, "latency_ms": 30},
    ]
    assertions = {
        "max_steps": 3,
        "expected_sequence": ["search", "read_doc"],
        "must_precede": [["search", "read_doc"]],
        "arg_invariants": [{"tool": "read_doc", "field": "id", "op": "equals", "value": "d1"}],
    }
    res = mod.replay_sandbox(calls, fixtures, assertions=assertions)
    assert res["passed"] is True
    assert res["simulated_total_latency_ms"] == 80.0
    assert res["unmatched_count"] == 0


def test_replay_sandbox_unmatched_and_errors() -> None:
    res = mod.replay_sandbox(
        calls=[{"tool": "missing_tool", "args": {}}, {"tool": "flaky", "args": {}}],
        fixtures=[{"tool": "flaky", "error": "timeout"}],
        strict_fixtures=True,
    )
    assert res["passed"] is False
    assert res["unmatched_count"] == 1
    assert res["simulated_error_count"] == 1


def test_check_invariants_failures() -> None:
    calls = [
        {"tool": "write", "args": {"limit": 999}},
        {"tool": "read", "args": {}},
        {"tool": "delete", "args": {}},
    ]
    assertions = {
        "max_steps": 2,
        "forbidden_tools": ["delete"],
        "must_precede": [["read", "write"]],
        "arg_invariants": [{"tool": "write", "field": "limit", "op": "max_val", "value": 100}],
    }
    res = mod.check_invariants(calls, assertions)
    assert res["passed"] is False
    codes = {f["code"] for f in res["failures"]}
    assert {"step_budget_exceeded", "forbidden_tool_called", "order_violation", "arg_invariant_failed"} <= codes


def test_validate_fixtures_duplicate_and_empty() -> None:
    rep = mod.validate_fixtures([
        {"tool": "ping", "response": "ok"},
        {"tool": "ping", "response": "ok2"},
        {"tool": "noop"},
    ])
    assert rep["valid"] is True
    assert rep["issue_count"] == 2


def test_diff_traces() -> None:
    b = [{"tool": "search", "args": {"q": "a"}}, {"tool": "read", "args": {"id": 1}}]
    c = [{"tool": "search", "args": {"q": "b"}}, {"tool": "read", "args": {"id": 1}}]
    d = mod.diff_traces(b, c)
    assert d["identical"] is False
    assert d["sequence_changed"] is False
    assert len(d["arg_diffs"]) == 1


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("validate_fixtures", {"fixtures": [{"tool": "a", "response": 1}]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("replay_sandbox", {"calls": "bad", "fixtures": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"calls": [{"tool": "ping"}], "fixtures": [{"tool": "ping", "response": "pong"}]})
    assert mod.main(["--tool", "replay_sandbox", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["passed"] is True
