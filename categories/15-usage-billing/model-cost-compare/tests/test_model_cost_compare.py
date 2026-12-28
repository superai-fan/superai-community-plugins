"""Tests for model-cost-compare plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

PLUGIN_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PLUGIN_ROOT / "src"))

import model_cost_compare as mod  # noqa: E402

PRICING = [
    {
        "name": "mini",
        "input_per_1m": 0.5,
        "cached_input_per_1m": 0.1,
        "output_per_1m": 1.5,
        "batch_discount_pct": 50,
        "quality_score": 78,
        "latency_ms": 180,
    },
    {
        "name": "balanced",
        "input_per_1m": 1.5,
        "cached_input_per_1m": 0.3,
        "output_per_1m": 6.0,
        "batch_discount_pct": 50,
        "quality_score": 88,
        "latency_ms": 420,
    },
    {
        "name": "dominated",
        "input_per_1m": 2.0,
        "cached_input_per_1m": 0.5,
        "output_per_1m": 8.0,
        "batch_discount_pct": 0,
        "quality_score": 82,
        "latency_ms": 600,
    },
    {
        "name": "frontier",
        "input_per_1m": 3.0,
        "cached_input_per_1m": 0.3,
        "output_per_1m": 15.0,
        "batch_discount_pct": 50,
        "quality_score": 96,
        "latency_ms": 900,
    },
]


def test_compare_models_and_pareto_frontier() -> None:
    res = mod.handle_tool(
        "compare_models",
        {
            "models": PRICING,
            "workload": {"input_tokens": 1_000_000, "output_tokens": 200_000, "cache_hit_ratio": 0.5},
        },
    )
    assert res["ok"] is True
    data = res["result"]
    assert data["cheapest_model"] == "mini"
    assert "dominated" not in data["pareto_frontier"]
    assert set(data["pareto_frontier"]) == {"mini", "balanced", "frontier"}


def test_batch_discount_applied() -> None:
    res = mod.handle_tool(
        "compare_models",
        {
            "models": PRICING[:1],
            "workload": {"input_tokens": 1_000_000, "output_tokens": 0, "batch_mode": True},
        },
    )
    assert res["ok"] is True
    row = res["result"]["models"][0]
    assert row["subtotal_before_batch_usd"] == 0.5
    assert row["total_cost_usd"] == 0.25
    assert row["batch_savings_usd"] == 0.25


def test_simulate_blended_routing_savings() -> None:
    res = mod.handle_tool(
        "simulate_blended_routing",
        {
            "models": PRICING,
            "workload": {"input_tokens": 500_000, "output_tokens": 100_000},
            "routes": {"mini": 0.7, "balanced": 0.2, "frontier": 0.1},
            "baseline_model": "frontier",
        },
    )
    assert res["ok"] is True
    assert res["result"]["savings_usd"] > 0
    assert res["result"]["savings_pct"] > 50.0


def test_sensitivity_matrix_flips_winner() -> None:
    models = [
        {"name": "low_in_high_out", "input_per_1m": 1.0, "cached_input_per_1m": 0.9, "output_per_1m": 12.0},
        {"name": "high_in_low_out", "input_per_1m": 3.0, "cached_input_per_1m": 0.2, "output_per_1m": 2.0},
    ]
    res = mod.handle_tool(
        "sensitivity_matrix",
        {"models": models, "cache_hit_ratios": [0.0, 0.9], "output_ratios": [0.05, 1.0]},
    )
    assert res["ok"] is True
    winners = {(c["cache_hit_ratio"], c["output_to_input_ratio"]): c["winner"] for c in res["result"]["cells"]}
    assert winners[(0.0, 0.05)] == "low_in_high_out"
    assert winners[(0.9, 1.0)] == "high_in_low_out"


def test_validation_errors() -> None:
    assert mod.handle_tool("compare_models", {"models": [], "workload": {}})["ok"] is False
    assert mod.handle_tool("simulate_blended_routing", {"models": PRICING, "workload": {}, "routes": {"missing": 1}})["ok"] is False
    assert mod.handle_tool("nope", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 3
    rc = mod.main(["--tool", "compare_models", "--args", json.dumps({"models": PRICING[:2], "workload": {"input_tokens": 100000}})])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True


def test_manifest_contract() -> None:
    manifest = json.loads((PLUGIN_ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID == "superai-model-cost-compare"
    assert manifest["category"] == "用量与计费"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["homepage"] == "https://superai.fan/plugins/model-cost-compare"
    assert len(manifest) == 14
