"""Tests for llm-cost-forecaster plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import llm_cost_forecaster as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-llm-cost-forecaster"
    assert manifest["slug"] == "llm-cost-forecaster"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/llm-cost-forecaster"
    assert manifest["zero_trust_verified"] is True
    tags_low = [t.lower() for t in manifest["intent_tags"]]
    assert 6 <= len(tags_low) <= 10 and len(tags_low) == len(set(tags_low))


def test_forecast_monthly_spend_growth_and_cap() -> None:
    res = mod.forecast_monthly_spend(
        monthly_requests=100_000,
        months=6,
        growth_mode="compound",
        monthly_growth_rate=0.25,
        monthly_budget_cap_usd=2000.0,
    )
    assert res["total_p95_usd"] > res["total_p50_usd"]
    assert res["first_cap_breach_month"] is not None
    assert len(res["projections"]) == 6


def test_forecast_monthly_spend_cache_saves_money() -> None:
    no_cache = mod.forecast_monthly_spend(monthly_requests=50_000, months=3, growth_mode="flat", cache_hit_ratio=0.0)
    cached = mod.forecast_monthly_spend(monthly_requests=50_000, months=3, growth_mode="flat", cache_hit_ratio=0.7)
    assert cached["total_p50_usd"] < no_cache["total_p50_usd"]


def test_model_tier_routing_cost_savings() -> None:
    tiers = [
        {"id": "mini", "share": 0.7, "input_cost_per_1m": 0.2, "output_cost_per_1m": 0.8},
        {"id": "flagship", "share": 0.3, "input_cost_per_1m": 5.0, "output_cost_per_1m": 15.0},
    ]
    res = mod.model_tier_routing_cost(monthly_requests=100_000, tiers=tiers, baseline_tier_id="flagship")
    assert res["savings_pct"] > 60.0
    assert res["blended_monthly_usd"] < res["baseline_monthly_usd"]


def test_compare_budget_scenarios() -> None:
    comp = mod.compare_budget_scenarios([
        {"name": "uncached", "monthly_requests": 50_000, "cache_hit_ratio": 0.0},
        {"name": "cached", "monthly_requests": 50_000, "cache_hit_ratio": 0.8},
    ], months=6)
    assert comp["lowest_cost_scenario"] == "cached"


def test_estimate_unit_economics_margin() -> None:
    ue = mod.estimate_unit_economics(avg_input_tokens=1000, avg_output_tokens=200, input_cost_per_1m=2.0, output_cost_per_1m=10.0, revenue_per_request=0.01)
    assert ue["cost_per_request_usd"] == 0.004
    assert ue["gross_margin_pct"] == 60.0


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("estimate_unit_economics", {"avg_input_tokens": 500, "avg_output_tokens": 100})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("forecast_monthly_spend", {"monthly_requests": 100, "months": 0})["ok"] is False
    assert mod.handle_tool("model_tier_routing_cost", {"monthly_requests": 100, "tiers": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"monthly_requests": 10000, "months": 3, "growth_mode": "flat"})
    assert mod.main(["--tool", "forecast_monthly_spend", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["months"] == 3
