"""Tests for superai-agent-memory-gc."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent

SAMPLE_ITEMS = [
    {"id": "sys_goal", "tokens": 200, "age_turns": 0, "citations": 5, "goal_linked": True, "pinned": True, "kind": "decision"},
    {"id": "recent_fact", "tokens": 300, "age_turns": 1, "citations": 3, "goal_linked": True, "kind": "fact"},
    {"id": "mid_note", "tokens": 400, "age_turns": 6, "citations": 2},
    {"id": "old_noise", "tokens": 500, "age_turns": 40, "citations": 0},
]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-agent-memory-gc"
    assert manifest["slug"] == "agent-memory-gc"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "local_bridge"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/agent-memory-gc"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_score_memory_items_orders_pinned_first() -> None:
    res = handle_tool("score_memory_items", {"items": SAMPLE_ITEMS})
    assert res["ok"] is True
    ids = [r["id"] for r in res["result"]["items"]]
    assert ids[0] == "sys_goal"
    assert ids[-1] == "old_noise"


def test_plan_gc_compaction_keep_summarize_evict() -> None:
    res = handle_tool("plan_gc_compaction", {"items": SAMPLE_ITEMS, "token_budget": 650, "summary_ratio": 0.25})
    assert res["ok"] is True
    body = res["result"]
    assert body["within_budget"] is True
    assert "sys_goal" in body["kept_ids"]
    assert "old_noise" in body["evicted_ids"]
    assert body["tokens_reclaimed"] > 0


def test_plan_gc_compaction_detects_pin_overflow() -> None:
    res = handle_tool("plan_gc_compaction", {"items": [{"id": "big_pin", "tokens": 500, "pinned": True}], "token_budget": 300})
    assert res["ok"] is True
    assert res["result"]["pin_overflow"] is True
    assert res["result"]["within_budget"] is False


def test_simulate_gc_rounds() -> None:
    rounds = [
        [{"id": "a1", "tokens": 300, "citations": 2, "goal_linked": True}, {"id": "a2", "tokens": 400, "age_turns": 15}],
        [{"id": "b1", "tokens": 350, "citations": 3}],
    ]
    res = handle_tool("simulate_gc_rounds", {"rounds": rounds, "token_budget": 600})
    assert res["ok"] is True
    assert res["result"]["round_count"] == 2
    assert res["result"]["final_tokens"] <= 600
    assert res["result"]["total_tokens_reclaimed"] > 0


def test_audit_memory_pins() -> None:
    res = handle_tool(
        "audit_memory_pins",
        {
            "token_budget": 1000,
            "pin_budget_cap_pct": 40.0,
            "stale_age_turns": 20,
            "items": [
                {"id": "p1", "tokens": 300, "pinned": True, "age_turns": 25, "citations": 0},
                {"id": "p2", "tokens": 200, "pinned": True, "age_turns": 2, "citations": 5},
            ],
        },
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["over_pin_cap"] is True
    assert body["stale_pin_ids"] == ["p1"]
    assert body["healthy"] is False


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("score_memory_items", {"items": []})["ok"] is False
    assert handle_tool("plan_gc_compaction", {"items": SAMPLE_ITEMS, "token_budget": 0})["ok"] is False
    assert handle_tool("simulate_gc_rounds", {"rounds": [], "token_budget": 100})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "score_memory_items", "--args", json.dumps({"items": SAMPLE_ITEMS})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["item_count"] == 4
    assert main(["--tool", "score_memory_items", "--args", "{bad"]) == 1
