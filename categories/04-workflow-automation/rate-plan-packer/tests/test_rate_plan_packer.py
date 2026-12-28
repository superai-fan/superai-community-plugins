"""Tests for rate-plan-packer plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rate_plan_packer as mod


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rate-plan-packer"
    assert manifest["category"] == "工作流与自动化"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_evaluate_tenant_usage_states() -> None:
    tier = {"name": "pro", "sustained_qps": 50, "burst": 100, "monthly_quota": 100000}
    ok = mod.evaluate_tenant_usage({"tenant": "t1", "sustained_qps": 20, "peak_burst": 40, "monthly_calls": 30000}, tier)
    assert ok["status"] == "healthy"

    thr = mod.evaluate_tenant_usage({"tenant": "t2", "sustained_qps": 60, "peak_burst": 80, "monthly_calls": 50000}, tier)
    assert thr["status"] == "throttled"
    assert thr["throttled_dimensions"] == ["sustained_qps"]


def test_simulate_fair_share_water_filling() -> None:
    res = mod.simulate_fair_share(cluster_qps=100, demands={"a": 80, "b": 40, "c": 10})
    assert res["allocations"]["c"] == 10.0
    assert res["allocations"]["b"] == 40.0
    assert res["allocations"]["a"] == 50.0
    assert res["throttled_qps"]["a"] == 30.0


def test_simulate_fair_share_noisy_neighbor_cap() -> None:
    res = mod.simulate_fair_share(cluster_qps=100, demands={"big": 95, "small": 20}, max_share_pct=60)
    assert res["allocations"]["big"] == 60.0
    assert res["allocations"]["small"] == 20.0


def test_simulate_credit_pool() -> None:
    calls = [{"endpoint": "search"}, {"endpoint": "export"}, {"endpoint": "export"}]
    res = mod.simulate_credit_pool(initial_credits=10, calls=calls, endpoint_weights={"search": 2, "export": 5})
    assert res["accepted_calls"] == 2
    assert res["rejected_calls"] == 1
    assert res["exhausted_at_index"] == 2


def test_compute_fleet_headroom() -> None:
    tenants = [{"tier_qps": 80, "peak_qps": 60}, {"tier_qps": 60, "peak_qps": 35}]
    hm = mod.compute_fleet_headroom(cluster_qps=100, tenants=tenants)
    assert hm["oversubscription_ratio"] == 1.4
    assert hm["status"] == "tight"


def test_recommend_tier_upgrades() -> None:
    tiers = [
        {"name": "free", "sustained_qps": 10, "burst": 20, "monthly_quota": 10000, "monthly_price": 0},
        {"name": "pro", "sustained_qps": 50, "burst": 100, "monthly_quota": 100000, "monthly_price": 49},
        {"name": "ent", "sustained_qps": 500, "burst": 1000, "monthly_quota": 5000000, "monthly_price": 299},
    ]
    tenants = [
        {"tenant": "t1", "current_tier": "free", "sustained_qps": 15, "peak_burst": 30, "monthly_calls": 20000},
        {"tenant": "t2", "current_tier": "free", "sustained_qps": 2, "peak_burst": 5, "monthly_calls": 1000},
    ]
    rec = mod.recommend_tier_upgrades(tenants, tiers)
    assert rec["upgrade_count"] == 1
    assert rec["recommendations"][0]["recommended_tier"] == "pro"
    assert rec["monthly_revenue_delta"] == 49.0


def test_cli_and_error_handling(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("simulate_fair_share", {"cluster_qps": 0, "demands": {}})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    payload = json.dumps({"cluster_qps": 100, "demands": {"a": 60, "b": 60}})
    assert mod.main(["--tool", "simulate_fair_share", "--args", payload]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["plugin_id"] == mod.PLUGIN_ID

    assert mod.main(["--tool", "simulate_fair_share", "--args", "{bad"]) == 2
