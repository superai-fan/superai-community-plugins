"""Tests for superai-moe-routing-calc."""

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
    assert manifest["id"] == PLUGIN_ID == "superai-moe-routing-calc"
    assert manifest["slug"] == "moe-routing-calc"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/moe-routing-calc"
    tags = manifest["intent_tags"]
    assert 6 <= len(tags) <= 10 and len({t.lower() for t in tags}) == len(tags)
    assert all(len(t) <= 40 for t in tags)
    assert 12 <= len(manifest["summary_en"]) <= 280
    assert 8 <= len(manifest["summary_zh"]) <= 200
    assert len(TOOL_SPEC) == 4


def test_calc_active_params_mixtral_like() -> None:
    res = handle_tool(
        "calc_active_params",
        {"num_layers": 32, "hidden_dim": 4096, "ffn_dim": 14336, "num_experts": 8, "top_k": 2, "vocab_size": 32000},
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["active_params_b"] < body["total_params_b"]
    assert body["sparsity_ratio"] > 0.6


def test_calc_load_balance_uniform_vs_collapsed() -> None:
    uni = handle_tool("calc_load_balance", {"token_fractions": [0.25, 0.25, 0.25, 0.25], "prob_means": [0.25, 0.25, 0.25, 0.25]})
    assert uni["ok"] is True
    assert uni["result"]["balanced"] is True
    assert uni["result"]["aux_loss_raw"] == 1.0
    assert uni["result"]["normalized_entropy"] == 1.0

    bad = handle_tool("calc_load_balance", {"token_fractions": [0.9, 0.05, 0.03, 0.02], "prob_means": [0.9, 0.05, 0.03, 0.02]})
    assert bad["ok"] is True
    assert bad["result"]["balanced"] is False
    assert bad["result"]["aux_loss_raw"] > 3.0


def test_simulate_capacity_factor_drops_and_sweep() -> None:
    res = handle_tool(
        "simulate_capacity_factor",
        {"expert_counts": [60, 10, 15, 15], "top_k": 1, "total_tokens": 100, "capacity_factor": 1.2, "sweep_factors": [1.0, 1.5, 2.5]},
    )
    assert res["ok"] is True
    body = res["result"]
    assert body["dropped_assignments"] == 30
    assert body["drop_rate"] == 0.3
    assert body["sweep"][0]["drop_rate"] >= body["sweep"][2]["drop_rate"]


def test_estimate_moe_bandwidth() -> None:
    b1 = handle_tool("estimate_moe_bandwidth", {"total_params_b": 47.0, "active_params_b": 13.0, "dtype_bytes": 2, "batch_size": 1})
    b16 = handle_tool("estimate_moe_bandwidth", {"total_params_b": 47.0, "active_params_b": 13.0, "dtype_bytes": 2, "batch_size": 16})
    assert b1["ok"] is True and b16["ok"] is True
    assert b1["result"]["bottleneck"] == "memory_bound"
    assert b16["result"]["bytes_read_per_step_gb"] >= b1["result"]["bytes_read_per_step_gb"]


def test_shared_experts_included() -> None:
    no_shared = handle_tool("calc_active_params", {"num_layers": 4, "hidden_dim": 512, "ffn_dim": 1024, "num_experts": 4, "top_k": 1, "shared_experts": 0})
    with_shared = handle_tool("calc_active_params", {"num_layers": 4, "hidden_dim": 512, "ffn_dim": 1024, "num_experts": 4, "top_k": 1, "shared_experts": 1})
    assert with_shared["result"]["active_params_b"] > no_shared["result"]["active_params_b"]


def test_error_handling() -> None:
    assert handle_tool("unknown", {})["ok"] is False
    assert handle_tool("calc_active_params", {"num_layers": 2, "hidden_dim": 64, "ffn_dim": 64, "num_experts": 2, "top_k": 3})["ok"] is False
    assert handle_tool("calc_load_balance", {"token_fractions": [0.5, 0.5], "prob_means": [1.0]})["ok"] is False
    assert handle_tool("estimate_moe_bandwidth", {"total_params_b": 5, "active_params_b": 10})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert len(listed["tools"]) == 4

    rc = main(["--tool", "calc_load_balance", "--args", json.dumps({"token_fractions": [0.5, 0.5], "prob_means": [0.5, 0.5]})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["balanced"] is True
    assert main(["--tool", "calc_load_balance", "--args", "{bad"]) == 1
