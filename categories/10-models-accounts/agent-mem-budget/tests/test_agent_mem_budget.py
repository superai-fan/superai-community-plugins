"""Tests for agent-mem-budget plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import agent_mem_budget as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-agent-mem-budget"
    assert manifest["slug"] == "agent-mem-budget"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/agent-mem-budget"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_allocate_budget_sums_to_usable() -> None:
    res = mod.allocate_budget(window_tokens=10000, output_reserve=2000, profile="rag")
    assert res["usable_input_tokens"] == 8000
    assert sum(res["allocations"].values()) == 8000
    assert res["allocations"]["rag"] > res["allocations"]["history"]


def test_rebalance_usage_spills_slack() -> None:
    usage = {"system": 500, "tools": 500, "rag": 6000, "scratchpad": 100, "history": 100}
    res = mod.rebalance_usage(window_tokens=10000, output_reserve=2000, usage=usage, profile="chat", allow_spill=True)
    assert res["status"] == "warning"
    assert res["total_trim_tokens"] == 0
    assert res["transfers"]


def test_rebalance_usage_over_budget_trims() -> None:
    usage = {"system": 1000, "tools": 2000, "rag": 4000, "scratchpad": 2000, "history": 2000}
    res = mod.rebalance_usage(window_tokens=10000, output_reserve=2000, usage=usage)
    assert res["status"] == "over_budget"
    assert res["total_trim_tokens"] == 3000


def test_simulate_turns_finds_overflow() -> None:
    sim = mod.simulate_turns(window_tokens=8000, turns=10, output_reserve=1000)
    assert sim["first_warning_turn"] is not None
    assert sim["first_overflow_turn"] is not None
    assert sim["first_warning_turn"] <= sim["first_overflow_turn"]


def test_recommend_profile() -> None:
    rec = mod.recommend_profile("coding", window_tokens=16000)
    assert rec["profile"] == "coding"
    assert "coding" in rec["available_profiles"]


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("allocate_budget", {"window_tokens": 4096})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("allocate_budget", {"window_tokens": 100})["ok"] is False
    assert mod.handle_tool("allocate_budget", {"window_tokens": 1000, "profile": "unknown"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"window_tokens": 16000, "profile": "research"})
    assert mod.main(["--tool", "allocate_budget", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["allocations"]["rag"] > 0
