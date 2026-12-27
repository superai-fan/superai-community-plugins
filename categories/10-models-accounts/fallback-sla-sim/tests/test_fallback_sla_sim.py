"""Tests for fallback-sla-sim plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import fallback_sla_sim as mod

EXPECTED_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-fallback-sla-sim"
    assert manifest["slug"] == "fallback-sla-sim"
    assert manifest["category"] == "模型与账号接入"
    assert manifest["execution_mode"] == "hybrid"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["license"] == "MIT"
    assert manifest["homepage"] == "https://" + "superai.fan/plugins/fallback-sla-sim"
    assert manifest["zero_trust_verified"] is True
    assert 6 <= len(manifest["intent_tags"]) <= 10


def test_calc_availability_parallel_and_series() -> None:
    par = mod.calc_availability([0.99, 0.99], topology="parallel")
    assert par["composite_availability"] == 0.9999
    assert par["nines"] == 4.0

    ser = mod.calc_availability([0.99, 0.99], topology="series")
    assert ser["composite_availability"] == 0.9801
    assert ser["downtime_minutes_per_month"] > par["downtime_minutes_per_month"]


def test_analyze_failover_chain_and_correlation() -> None:
    providers = [
        {"id": "primary", "availability": 0.99, "latency_ms": 400, "timeout_ms": 1000, "cost_per_1k": 0.002},
        {"id": "backup", "availability": 0.99, "latency_ms": 700, "timeout_ms": 1500, "cost_per_1k": 0.005},
    ]
    res = mod.analyze_failover_chain(providers, correlated_failure_prob=0.0)
    assert res["composite_availability"] == 0.9999
    assert res["composite_nines"] == 4.0
    assert res["blended_cost_per_1k"] > 0.002
    assert res["worst_case_latency_ms"] >= res["expected_latency_ms"]

    corr = mod.analyze_failover_chain(providers, correlated_failure_prob=0.001)
    assert corr["composite_availability"] < res["composite_availability"]


def test_calc_rate_spillover_drops_excess() -> None:
    providers = [
        {"id": "p1", "capacity_rpm": 100, "cost_per_1k": 1.0},
        {"id": "p2", "capacity_rpm": 50, "cost_per_1k": 2.0},
    ]
    res = mod.calc_rate_spillover(demand_rpm=200, providers=providers)
    assert res["served_rpm"] == 150.0
    assert res["dropped_rpm"] == 50.0
    assert res["drop_ratio_pct"] == 25.0
    assert res["allocations"][0]["spillover_out_rpm"] == 100.0


def test_optimize_traffic_split_feasible_and_infeasible() -> None:
    p1 = {"availability": 0.985, "cost_per_1k": 1.0, "latency_ms": 300}
    p2 = {"availability": 0.999, "cost_per_1k": 5.0, "latency_ms": 700}
    res = mod.optimize_traffic_split(p1, p2, step_pct=10, objective="cost", min_availability=0.992)
    assert res["feasible"] is True
    assert res["best"]["blended_availability"] >= 0.992
    assert res["best"]["primary_pct"] == 50

    infeas = mod.optimize_traffic_split(p1, {"availability": 0.98, "cost_per_1k": 1.0, "latency_ms": 100}, min_availability=0.999)
    assert infeas["feasible"] is False


def test_handle_tool_envelope_and_errors() -> None:
    ok = mod.handle_tool("calc_availability", {"availabilities": [0.99, 0.99]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID

    assert mod.handle_tool("calc_availability", {"availabilities": [1.5]})["ok"] is False
    assert mod.handle_tool("calc_availability", {"availabilities": [], "topology": "parallel"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 4

    args = json.dumps({"availabilities": [0.999, 0.999], "topology": "parallel"})
    assert mod.main(["--tool", "calc_availability", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["nines"] == 6.0


def test_spillover_zero_demand_edge() -> None:
    res = mod.calc_rate_spillover(0, [{"id": "p1", "capacity_rpm": 100, "cost_per_1k": 1.0}])
    assert res["served_rpm"] == 0.0
    assert res["drop_ratio_pct"] == 0.0
