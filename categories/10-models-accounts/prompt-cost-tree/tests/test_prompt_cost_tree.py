"""Tests for superai-prompt-cost-tree."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent

SAMPLE_TREE = {
    "name": "agent_run",
    "children": [
        {"name": "system", "category": "system", "input_tokens": 1000, "cached_input_tokens": 500},
        {"name": "tools", "category": "tools", "input_tokens": 2000},
        {
            "name": "subagent",
            "category": "subagent",
            "children": [
                {"name": "rag_chunks", "category": "rag", "input_tokens": 4000, "output_tokens": 200},
                {"name": "retry_call", "category": "retry", "input_tokens": 1500, "output_tokens": 300},
            ],
        },
    ],
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-prompt-cost-tree"
    assert manifest["slug"] == "prompt-cost-tree"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/prompt-cost-tree"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_rollup_cost_tree_and_cache_discount() -> None:
    res = handle_tool("rollup_cost_tree", {"tree": SAMPLE_TREE, "cache_discount": 0.5})
    assert res["ok"] is True
    body = res["result"]
    assert body["total_tokens"] == 9000
    assert body["total_cached_input_tokens"] == 500
    assert body["leaf_count"] == 4
    assert "rag" in body["by_category"]
    share_sum = sum(v["cost_share_pct"] for v in body["by_category"].values())
    assert abs(share_sum - 100.0) < 0.2


def test_find_pruning_levers_ranks_savings() -> None:
    res = handle_tool("find_pruning_levers", {"tree": SAMPLE_TREE, "top_k": 2})
    assert res["ok"] is True
    levers = res["result"]["top_levers"]
    assert len(levers) == 2
    assert levers[0]["estimated_savings_usd"] >= levers[1]["estimated_savings_usd"]
    assert res["result"]["combined_estimated_savings_usd"] > 0


def test_compare_cost_trees_savings() -> None:
    smaller = {
        "name": "agent_run",
        "children": [
            {"name": "system", "category": "system", "input_tokens": 800, "cached_input_tokens": 600},
            {"name": "rag_chunks", "category": "rag", "input_tokens": 2000, "output_tokens": 100},
        ],
    }
    res = handle_tool("compare_cost_trees", {"baseline_tree": SAMPLE_TREE, "candidate_tree": smaller})
    assert res["ok"] is True
    assert res["result"]["cost_delta_usd"] < 0
    assert res["result"]["cost_delta_pct"] < -50.0


def test_check_budget_allocation() -> None:
    ok_res = handle_tool(
        "check_budget_allocation",
        {"tree": SAMPLE_TREE, "max_total_usd": 1.0, "max_category_share_pct": {"rag": 60}},
    )
    assert ok_res["ok"] is True and ok_res["result"]["within_budget"] is True

    bad_res = handle_tool(
        "check_budget_allocation",
        {"tree": SAMPLE_TREE, "max_total_usd": 0.01, "max_category_share_pct": {"rag": 10}},
    )
    assert bad_res["ok"] is True
    assert bad_res["result"]["within_budget"] is False
    assert len(bad_res["result"]["violations"]) == 2


def test_multiplier_scaling() -> None:
    tree = {"name": "loop", "children": [{"name": "step", "category": "rag", "input_tokens": 1000, "multiplier": 3}]}
    res = handle_tool("rollup_cost_tree", {"tree": tree})
    assert res["ok"] is True
    assert res["result"]["total_tokens"] == 3000


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("rollup_cost_tree", {"tree": {}})["ok"] is False
    assert handle_tool("rollup_cost_tree", {"tree": SAMPLE_TREE, "cache_discount": 1.5})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "rollup_cost_tree", "--args", json.dumps({"tree": SAMPLE_TREE})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_tokens"] == 9000
    assert main(["--tool", "rollup_cost_tree", "--args", "{bad"]) == 1
