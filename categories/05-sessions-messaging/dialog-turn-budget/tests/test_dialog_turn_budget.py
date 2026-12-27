"""Tests for dialog-turn-budget plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import dialog_turn_budget as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def _sample_thread() -> list[dict]:
    return [
        {"role": "system", "content": "You are a helpful engineering assistant."},
        {"role": "user", "content": "Project kickoff: 请记住我们要发布 v2.0 版本。", "pinned": True},
        {"role": "assistant", "content": "Noted, targeting v2.0 release."},
        {"role": "user", "content": "Can you look up the weather status and recent build summary for staging?" * 2},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"id": "call_1", "type": "function", "function": {"name": "get_build", "arguments": "{}"}}],
        },
        {"role": "tool", "tool_call_id": "call_1", "content": "Build #42 green with 180 passing unit checks."},
        {"role": "assistant", "content": "Staging build #42 is green with 180 passing checks."},
        {"role": "user", "content": "Great, what is the final deployment checklist?"},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-dialog-turn-budget"
    assert manifest["slug"] == "dialog-turn-budget"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_estimate_tokens_bilingual_and_overhead() -> None:
    msgs = [
        {"role": "system", "content": "Be brief."},
        {"role": "user", "name": "alice", "content": "你好世界 Hello world"},
        {
            "role": "assistant",
            "content": "",
            "tool_calls": [{"id": "tc_1", "function": {"name": "lookup", "arguments": "{\"q\": \"x\"}"}}],
        },
    ]
    res = mod.estimate_tokens(msgs)
    assert res["turn_count"] == 3
    assert res["cjk_chars"] == 4
    assert res["latin_chars"] > 0
    assert res["overhead_tokens"] == 4 * 3 + 1 + 6
    assert res["reply_overhead"] == 3
    assert res["tool_call_count"] == 1
    assert res["total_tokens"] == res["content_tokens"] + res["overhead_tokens"] + res["reply_overhead"]


def test_validate_tool_pairs_valid_and_broken() -> None:
    ok = mod.validate_tool_pairs(_sample_thread())
    assert ok["valid"] is True
    assert ok["complete_pairs"] == 1
    assert ok["orphan_tool_calls"] == []
    assert ok["orphan_tool_results"] == []

    broken = [
        {"role": "assistant", "content": "", "tool_calls": [{"id": "c1", "function": {"name": "a"}}]},
        {"role": "user", "content": "interrupt"},
        {"role": "tool", "tool_call_id": "c2", "content": "stray"},
    ]
    bad = mod.validate_tool_pairs(broken)
    assert bad["valid"] is False
    assert len(bad["orphan_tool_calls"]) == 1
    assert len(bad["orphan_tool_results"]) == 1


def test_plan_turn_budget_does_not_mutate_input() -> None:
    msgs = _sample_thread()
    original_len = len(msgs)
    plan = mod.plan_turn_budget(msgs, max_tokens=120, reserve_output_tokens=20, strategy="tool_pair_safe")
    assert len(msgs) == original_len
    assert plan["effective_budget"] == 100
    assert plan["fits_without_trim"] is False
    assert plan["projected_tokens"] <= 100
    assert plan["tool_pairs_valid_after"] is True
    assert 0 in plan["keep_indices"]


def test_trim_tool_pair_safe_preserves_system_pinned_and_atomic_pairs() -> None:
    msgs = _sample_thread()
    res = mod.trim_conversation(msgs, max_tokens=140, reserve_output_tokens=10, strategy="tool_pair_safe")
    tel = res["telemetry"]
    assert tel["truncated_to_fit"] is True
    assert tel["tool_pairs_valid"] is True
    assert tel["preserved_system_count"] == 1
    assert tel["tokens_after"] <= 130
    assert any(m.get("pinned") for m in res["messages"])
    assert tel["tokens_saved"] > 0


def test_trim_sliding_window_and_keep_pinned_head() -> None:
    msgs = _sample_thread()
    sw = mod.trim_conversation(msgs, max_tokens=110, strategy="sliding_window")
    assert sw["telemetry"]["truncated_to_fit"] is True
    assert sw["telemetry"]["tool_pairs_valid"] is True
    assert sw["messages"][-1]["role"] == "user"

    kph = mod.trim_conversation(msgs, max_tokens=115, strategy="keep_pinned_head")
    assert kph["telemetry"]["truncated_to_fit"] is True
    assert 1 in kph["keep_indices"]


def test_trim_priority_score_keeps_high_priority_turn() -> None:
    msgs = [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "Old chatter " * 8, "priority": 0},
        {"role": "user", "content": "Critical requirement: keep audit trail.", "priority": 5},
        {"role": "assistant", "content": "Filler reply " * 8, "priority": 0},
        {"role": "user", "content": "Final question?"},
    ]
    res = mod.trim_conversation(msgs, max_tokens=70, strategy="priority_score", keep_recent=1)
    contents = [m["content"] for m in res["messages"]]
    assert "Critical requirement: keep audit trail." in contents
    assert res["telemetry"]["truncated_to_fit"] is True


def test_compare_strategies_returns_all_four() -> None:
    comp = mod.compare_strategies(_sample_thread(), max_tokens=120, reserve_output_tokens=15)
    names = [s["strategy"] for s in comp["strategies"]]
    assert set(names) == set(mod.STRATEGIES)
    assert comp["recommended_strategy"] in mod.STRATEGIES
    assert comp["effective_budget"] == 105


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("estimate_tokens", {"messages": "bad"})["ok"] is False
    assert mod.handle_tool("trim_conversation", {"messages": _sample_thread(), "max_tokens": 0})["ok"] is False
    assert mod.handle_tool("trim_conversation", {"messages": _sample_thread(), "max_tokens": 50, "reserve_output_tokens": 60})["ok"] is False
    assert mod.handle_tool("trim_conversation", {"messages": _sample_thread(), "max_tokens": 50, "strategy": "magic"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main([
        "--tool", "estimate_tokens",
        "--args", json.dumps({"messages": [{"role": "user", "content": "Hello 你好"}]}),
    ]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID
    assert ran["result"]["cjk_chars"] == 2
