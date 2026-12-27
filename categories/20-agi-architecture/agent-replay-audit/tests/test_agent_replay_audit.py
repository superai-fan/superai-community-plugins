"""Unit tests for agent-replay-audit plugin."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_trace,
    build_replay_summary,
    diff_traces,
    handle_tool_call,
    profile_latency,
)
from src.agent_replay_audit import main


def _looping_trace() -> list[dict]:
    return [
        {"step": 1, "tool": "search", "args": {"q": "policy"}, "latency_ms": 100, "tokens": 200, "status": "ok"},
        {"step": 2, "tool": "fetch", "args": {"id": 1}, "latency_ms": 400, "tokens": 300, "status": "error", "error": "timeout"},
        {"step": 3, "tool": "search", "args": {"q": "policy"}, "latency_ms": 110, "tokens": 200, "status": "error", "error": "empty"},
        {"step": 4, "tool": "fetch", "args": {"id": 1}, "latency_ms": 420, "tokens": 300, "status": "error", "error": "timeout"},
        {"step": 5, "tool": "summarize", "args": {"mode": "short"}, "latency_ms": 150, "tokens": 100, "status": "ok"},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-agent-replay-audit"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_trace",
        "profile_latency",
        "build_replay_summary",
        "diff_traces",
    }


def test_audit_trace_detects_loop_redundant_and_errors():
    res = audit_trace(steps=_looping_trace(), repeat_threshold=2, error_streak_threshold=3)
    kinds = {f["kind"] for f in res["findings"]}
    assert "periodic_loop" in kinds
    assert "redundant_call" in kinds
    assert "error_streak" in kinds
    assert res["wasted_tokens"] == 500
    assert res["health_score"] < 60


def test_audit_trace_from_jsonl():
    jsonl = "\n".join(json.dumps(s) for s in _looping_trace()[:2])
    res = audit_trace(jsonl=jsonl)
    assert res["step_count"] == 2
    assert res["loop_count"] == 0
    assert res["health_score"] == 100


def test_profile_latency_identifies_bottleneck():
    prof = profile_latency(steps=_looping_trace())
    assert prof["top_bottleneck"] == "fetch"
    fetch_row = prof["tools"][0]
    assert fetch_row["calls"] == 2
    assert fetch_row["error_rate"] == 1.0
    assert fetch_row["p95_latency_ms"] == 420.0


def test_build_replay_summary_has_flags_and_tips():
    summary = build_replay_summary(steps=_looping_trace(), max_entries=4)
    assert summary["shown_steps"] == 4
    assert summary["total_steps"] == 5
    assert summary["recommendations"]
    assert any(entry["flags"] for entry in summary["timeline"])


def test_diff_traces_improved_and_regressed():
    clean = [
        {"step": 1, "tool": "search", "args": {"q": "policy"}, "latency_ms": 100, "tokens": 150, "status": "ok"},
        {"step": 2, "tool": "summarize", "args": {"mode": "short"}, "latency_ms": 120, "tokens": 100, "status": "ok"},
    ]
    imp = diff_traces(_looping_trace(), clean)
    assert imp["verdict"] == "improved"
    assert imp["token_delta"] < 0
    reg = diff_traces(clean, _looping_trace())
    assert reg["verdict"] == "regressed"


def test_validation_errors():
    with pytest.raises(ValueError, match="steps or jsonl"):
        audit_trace()
    with pytest.raises(ValueError, match="invalid JSON"):
        audit_trace(jsonl="{bad json")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli(capsys):
    res = handle_tool_call("profile_latency", {"steps": _looping_trace()})
    assert res["top_bottleneck"] == "fetch"
    assert main(["--list-tools"]) == 0
    spec = json.loads(capsys.readouterr().out)
    assert spec["plugin_id"] == PLUGIN_ID
    args = json.dumps({"steps": _looping_trace()})
    assert main(["--tool", "audit_trace", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["loop_count"] >= 1
