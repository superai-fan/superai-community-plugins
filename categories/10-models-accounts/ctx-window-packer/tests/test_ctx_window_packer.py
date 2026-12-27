"""Tests for ctx-window-packer plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import ctx_window_packer as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-ctx-window-packer"
    assert manifest["slug"] == "ctx-window-packer"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/ctx-window-packer"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_pack_context_greedy_respects_pinned_and_caps() -> None:
    items = [
        {"id": "sys", "section": "system", "tokens": 20, "priority": 10, "pinned": True},
        {"id": "doc1", "section": "retrieved", "tokens": 40, "priority": 80},
        {"id": "doc2", "section": "retrieved", "tokens": 40, "priority": 70},
        {"id": "usr", "section": "user", "tokens": 20, "priority": 90, "pinned": True},
    ]
    res = mod.pack_context(budget=120, reserve_output=20, items=items, section_caps={"retrieved": 50})
    assert res["available_tokens"] == 100
    assert "sys" in res["packed_ids"]
    assert "usr" in res["packed_ids"]
    assert "doc1" in res["packed_ids"]
    assert "doc2" not in res["packed_ids"]
    assert res["used_tokens"] == 80
    assert res["dropped"][0]["reason"] == "section_cap_exceeded"


def test_pack_context_knapsack_beats_greedy() -> None:
    # Capacity=100. A: 60 tok, val=66 (density 1.1). B: 50 tok, val=50 (1.0). C: 50 tok, val=50 (1.0).
    items = [
        {"id": "A", "section": "retrieved", "tokens": 60, "priority": 66},
        {"id": "B", "section": "retrieved", "tokens": 50, "priority": 50},
        {"id": "C", "section": "retrieved", "tokens": 50, "priority": 50},
    ]
    g = mod.pack_context(budget=100, items=items, strategy="greedy")
    k = mod.pack_context(budget=100, items=items, strategy="knapsack")
    assert g["packed_ids"] == ["A"]
    assert set(k["packed_ids"]) == {"B", "C"}
    assert k["retained_priority"] > g["retained_priority"]


def test_pack_context_dependencies_and_cycle_detection() -> None:
    items = [
        {"id": "base", "section": "tools", "tokens": 60, "priority": 20},
        {"id": "child", "section": "tools", "tokens": 20, "priority": 90, "depends_on": ["base"]},
    ]
    res = mod.pack_context(budget=40, items=items, strategy="greedy")
    assert res["packed_ids"] == []
    assert any(d["id"] == "child" and "dependency_dropped:base" in d["reason"] for d in res["dropped"])

    cyc = [
        {"id": "x", "tokens": 10, "depends_on": ["y"]},
        {"id": "y", "tokens": 10, "depends_on": ["x"]},
    ]
    chk = mod.validate_dependencies(cyc)
    assert chk["valid"] is False
    assert len(chk["cycles"]) == 1


def test_estimate_items_and_overhead() -> None:
    items = [
        {"id": "a", "section": "system", "content": "You are a helpful assistant."},
        {"id": "b", "section": "retrieved", "content": "中文测试文本内容。"},
    ]
    res = mod.estimate_items(items, overhead_per_item=4)
    assert res["item_count"] == 2
    assert res["total_tokens"] == res["section_tokens"]["system"] + res["section_tokens"]["retrieved"]
    assert res["total_tokens"] > 8


def test_simulate_budgets_monotonic() -> None:
    items = [
        {"id": "s", "section": "system", "tokens": 20, "priority": 100, "pinned": True},
        {"id": "r1", "section": "retrieved", "tokens": 30, "priority": 50},
        {"id": "r2", "section": "retrieved", "tokens": 40, "priority": 40},
    ]
    sim = mod.simulate_budgets([60, 100, 150], items, reserve_output=10)
    vals = [sc["retained_priority"] for sc in sim["scenarios"]]
    assert vals == sorted(vals)
    assert sim["scenarios"][-1]["packed_count"] == 3


def test_format_packed_prompt_text_and_messages() -> None:
    packed = [
        {"id": "u1", "section": "user", "content": "Hi", "order": 1},
        {"id": "s1", "section": "system", "content": "Rules", "order": 0},
    ]
    txt = mod.format_packed_prompt(packed, output_format="text")
    assert txt["text"].startswith("[SYSTEM:s1]")
    msgs = mod.format_packed_prompt(packed, output_format="messages")
    assert msgs["messages"][0]["role"] == "system"
    assert msgs["messages"][1]["role"] == "user"


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("estimate_items", {"items": [{"id": "a", "content": "hello"}]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "estimate_items"

    assert mod.handle_tool("pack_context", {"budget": 10, "reserve_output": 20, "items": []})["ok"] is False
    assert mod.handle_tool("pack_context", {"budget": 100, "items": [], "strategy": "magic"})["ok"] is False
    assert mod.handle_tool("pack_context", {"budget": 100, "items": [{"id": "a", "tokens": 1}, {"id": "a", "tokens": 2}]})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"budget": 100, "items": [{"id": "a", "tokens": 25, "priority": 10}]})
    assert mod.main(["--tool", "pack_context", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["packed_ids"] == ["a"]
