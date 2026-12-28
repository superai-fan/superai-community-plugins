"""Tests for pipeline-cost-est plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import pipeline_cost_est as mod


def _sample_steps() -> list[dict]:
    return [
        {"id": "build", "duration_sec": 120, "rate_per_min": 0.016, "artifact_gb": 0.5},
        {"id": "test", "duration_sec": 300, "rate_per_min": 0.008, "parallelism": 4, "failure_prob": 0.2, "max_retries": 2},
        {"id": "notify", "duration_sec": 5, "rate_per_min": 0.008, "api_cost": 0.01},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-pipeline-cost-est"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_estimate_run_cost_breakdown() -> None:
    est = mod.estimate_run_cost(_sample_steps())
    assert est["expected_cost"] > 0
    assert est["p95_cost"] >= est["expected_cost"]
    assert est["worst_case_cost"] >= est["p95_cost"]
    assert est["retry_overhead_cost"] > 0


def test_forecast_monthly_cost_with_discount() -> None:
    fc = mod.forecast_monthly_cost(_sample_steps(), runs_per_day=50, days_per_month=30, discount_pct=10)
    assert fc["monthly_runs"] == 1500.0
    assert fc["monthly_expected_cost"] < fc["monthly_gross_cost"]
    assert abs(fc["monthly_expected_cost"] * 12 - fc["annual_expected_cost"]) < 0.02


def test_rank_cost_hotspots_pareto() -> None:
    hs = mod.rank_cost_hotspots(_sample_steps())
    assert hs["hotspots"][0]["id"] == "test"
    assert "test" in hs["pareto_80_steps"]
    assert hs["hotspots"][0]["optimization_hint"]


def test_compare_scenarios_detects_savings() -> None:
    base = _sample_steps()
    opt = [
        {"id": "build", "duration_sec": 60, "rate_per_min": 0.008, "artifact_gb": 0.1},
        {"id": "test", "duration_sec": 180, "rate_per_min": 0.008, "parallelism": 2},
    ]
    cmp_res = mod.compare_scenarios(base, [{"name": "cached", "steps": opt}], runs_per_day=100)
    assert cmp_res["best_scenario"] == "cached"
    assert cmp_res["comparisons"][0]["saves_money"] is True


def test_check_budget_gate_states() -> None:
    assert mod.check_budget_gate(_sample_steps(), runs_per_day=100, monthly_budget=1.0)["verdict"] == "block"
    assert mod.check_budget_gate(_sample_steps(), runs_per_day=10, monthly_budget=5000.0)["verdict"] == "pass"


def test_invalid_inputs_rejected() -> None:
    assert mod.handle_tool("estimate_run_cost", {"steps": []})["ok"] is False
    assert mod.handle_tool("check_budget_gate", {"steps": _sample_steps(), "runs_per_day": 1, "monthly_budget": 0})["ok"] is False


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"steps": _sample_steps()})
    assert mod.main(["--tool", "rank_cost_hotspots", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "estimate_run_cost", "--args", "{bad"]) == 2
