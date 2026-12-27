"""Tests for agent-loop-guard plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import agent_loop_guard as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-agent-loop-guard"
    assert manifest["slug"] == "agent-loop-guard"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/agent-loop-guard"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_check_agent_loop_exact_repeats_and_stop() -> None:
    steps = [{"action": "search", "args": {"q": "same"}}] * 4
    res = mod.check_agent_loop(steps, repeat_threshold=3)
    assert res["loop_detected"] is True
    assert res["intervention"] == "stop"
    assert any(f["type"] == "exact_repeat_loop" for f in res["findings"])


def test_detect_oscillation_abab() -> None:
    steps = [
        {"action": "read", "args": {"f": "a"}},
        {"action": "write", "args": {"f": "a"}},
        {"action": "read", "args": {"f": "a"}},
        {"action": "write", "args": {"f": "a"}},
    ]
    osc = mod.detect_oscillation(steps)
    assert osc["oscillation_detected"] is True
    assert osc["cycles"][0]["period"] == 2


def test_check_agent_loop_error_storm_and_stagnation() -> None:
    steps = [
        {"action": "call1", "status": "error", "error": "timeout", "state": "s0"},
        {"action": "call2", "status": "error", "error": "timeout", "state": "s0"},
        {"action": "call3", "status": "error", "error": "timeout", "state": "s0"},
    ]
    res = mod.check_agent_loop(steps, error_threshold=3, stagnation_threshold=3)
    types = {f["type"] for f in res["findings"]}
    assert "error_retry_storm" in types
    assert "state_stagnation" in types


def test_measure_progress_healthy_trace() -> None:
    steps = [
        {"action": "list", "state": "s1"},
        {"action": "read", "state": "s2"},
        {"action": "edit", "state": "s3"},
    ]
    p = mod.measure_progress(steps)
    assert p["progress_score"] == 100.0
    assert p["max_stagnation_streak"] == 0


def test_evaluate_next_action_allow_and_warn() -> None:
    hist = [
        {"action": "search", "args": {"q": "x"}},
        {"action": "search", "args": {"q": "x"}},
    ]
    warn = mod.evaluate_next_action(hist, {"action": "search", "args": {"q": "x"}}, repeat_threshold=3)
    assert warn["decision"] == "warn"
    allow = mod.evaluate_next_action(hist, {"action": "read", "args": {"id": 1}}, repeat_threshold=3)
    assert allow["decision"] == "allow"


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("measure_progress", {"steps": [{"action": "a"}]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("check_agent_loop", {"steps": [], "repeat_threshold": 1})["ok"] is False
    assert mod.handle_tool("detect_oscillation", {"steps": [], "max_period": 1})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"steps": [{"action": "a"}, {"action": "b"}]})
    assert mod.main(["--tool", "check_agent_loop", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["intervention"] == "continue"
