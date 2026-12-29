"""Tests for superai-speculative-dec."""

from __future__ import annotations

import json
from pathlib import Path

from src import PLUGIN_ID, TOOL_SPEC, handle_tool, main

ROOT = Path(__file__).resolve().parent.parent


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == PLUGIN_ID == "superai-speculative-dec"
    assert manifest["slug"] == "speculative-dec"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/speculative-dec"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_calc_speedup_basic_and_latency() -> None:
    res = handle_tool("calc_speedup", {"alpha": 0.8, "gamma": 4, "cost_ratio": 0.1, "target_step_ms": 20.0})
    assert res["ok"] is True
    body = res["result"]
    assert body["profitable"] is True
    assert body["expected_tokens_per_step"] > 3.3
    assert body["net_speedup"] > 2.3
    assert body["speculative_tok_per_sec"] > body["baseline_tok_per_sec"]


def test_calc_speedup_alpha_one_edge() -> None:
    res = handle_tool("calc_speedup", {"alpha": 1.0, "gamma": 4, "cost_ratio": 0.25})
    assert res["ok"] is True
    assert res["result"]["expected_tokens_per_step"] == 5.0
    assert res["result"]["net_speedup"] == 2.5


def test_sweep_gamma_finds_peak() -> None:
    res = handle_tool("sweep_gamma", {"alpha": 0.7, "cost_ratio": 0.15, "max_gamma": 10})
    assert res["ok"] is True
    body = res["result"]
    assert body["recommend_enable"] is True
    assert 1 <= body["optimal_gamma"] <= 10
    assert body["best_speedup"] == max(p["net_speedup"] for p in body["curve"])


def test_find_breakeven_alpha_achievable_and_unachievable() -> None:
    ok_res = handle_tool("find_breakeven_alpha", {"gamma": 4, "cost_ratio": 0.1, "target_speedup": 1.0})
    assert ok_res["ok"] is True
    alpha = ok_res["result"]["breakeven_alpha"]
    assert alpha is not None and 0.0 < alpha < 1.0

    check = handle_tool("calc_speedup", {"alpha": alpha, "gamma": 4, "cost_ratio": 0.1})
    assert abs(check["result"]["net_speedup"] - 1.0) < 0.01

    bad_res = handle_tool("find_breakeven_alpha", {"gamma": 2, "cost_ratio": 0.5, "target_speedup": 5.0})
    assert bad_res["ok"] is True
    assert bad_res["result"]["achievable"] is False


def test_compare_draft_models() -> None:
    res = handle_tool(
        "compare_draft_models",
        {
            "candidates": [
                {"name": "tiny-0.5b", "alpha": 0.65, "cost_ratio": 0.05},
                {"name": "small-1.5b", "alpha": 0.85, "cost_ratio": 0.12},
                {"name": "heavy-3b", "alpha": 0.88, "cost_ratio": 0.35},
            ]
        },
    )
    assert res["ok"] is True
    assert res["result"]["best_candidate"] == "small-1.5b"
    assert len(res["result"]["ranking"]) == 3


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("calc_speedup", {"alpha": 1.5, "gamma": 4, "cost_ratio": 0.1})["ok"] is False
    assert handle_tool("sweep_gamma", {"alpha": 0.7, "cost_ratio": 0.1, "max_gamma": 0})["ok"] is False
    assert handle_tool("find_breakeven_alpha", {"gamma": 0, "cost_ratio": 0.1})["ok"] is False
    assert handle_tool("compare_draft_models", {"candidates": []})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "calc_speedup", "--args", json.dumps({"alpha": 0.75, "gamma": 3, "cost_ratio": 0.1})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["profitable"] is True
    assert main(["--tool", "calc_speedup", "--args", "{bad"]) == 1
