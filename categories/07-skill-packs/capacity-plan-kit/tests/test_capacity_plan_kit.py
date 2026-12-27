"""Tests for capacity-plan-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import capacity_plan_kit as mod

EXPECTED_MANIFEST_KEYS = {
    "id",
    "slug",
    "name_en",
    "name_zh",
    "version",
    "category",
    "execution_mode",
    "compat",
    "license",
    "intent_tags",
    "summary_en",
    "summary_zh",
    "homepage",
    "zero_trust_verified",
}


def test_manifest_and_skill_md() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == EXPECTED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-capacity-plan-kit"
    assert manifest["category"] == "技能包"
    assert manifest["execution_mode"] == "skill_md"
    assert manifest["compat"] == ["superai", "mcp", "dsh", "skill_md"]
    assert 6 <= len(manifest["intent_tags"]) <= 10
    assert manifest["zero_trust_verified"] is True

    skill = (ROOT / "SKILL.md").read_text(encoding="utf-8")
    assert skill.startswith("---\n")
    assert "name: capacity-plan-kit" in skill
    assert "N+1" in skill and "exhaustion" in skill.lower()


def test_forecast_growth_linear_and_compound() -> None:
    lin = mod.forecast_growth(100, 10, 6, model="linear")
    cmp = mod.forecast_growth(100, 10, 6, model="compound")
    assert lin["final_value"] == 160.0
    assert cmp["final_value"] > lin["final_value"]
    assert len(cmp["series"]) == 7


def test_compute_redundancy_headroom() -> None:
    res = mod.compute_redundancy_headroom(nodes=4, capacity_per_node=250, peak_load=600, failover_nodes=1, target_max_util_pct=75)
    assert res["effective_n_plus_k_capacity"] == 750.0
    assert res["failover_utilization_pct"] == 80.0
    assert res["healthy"] is False
    assert res["recommended_nodes"] == 5


def test_estimate_exhaustion() -> None:
    res = mod.estimate_exhaustion(current=500, capacity=1000, monthly_growth_pct=15, model="compound", start_date="2027-01-01")
    assert res["breaches_within_horizon"] is True
    assert res["warning_month"] < res["exhaustion_month"]
    assert res["exhaustion_date"] is not None


def test_compare_scenarios() -> None:
    res = mod.compare_scenarios(current=500, capacity=1200, monthly_growth_pct=10, months=12)
    assert len(res["scenarios"]) == 3
    names = [s["scenario"] for s in res["scenarios"]]
    assert names == ["baseline", "expected", "surge"]
    assert res["scenarios"][2]["breaches"] is True


def test_render_capacity_memo_envelope() -> None:
    out = mod.handle_tool(
        "render_capacity_memo",
        {
            "service": "orders-api",
            "current": 600,
            "capacity": 1200,
            "monthly_growth_pct": 10,
            "months": 12,
            "unit": "QPS",
            "start_date": "2027-01-01",
        },
    )
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["tool"] == "render_capacity_memo"
    assert "# Capacity Planning Memo: orders-api" in out["result"]["markdown"]


def test_error_handling() -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("forecast_growth", {"current": -1, "monthly_growth_pct": 5, "months": 6})["ok"] is False
    assert mod.handle_tool("estimate_exhaustion", {"current": 10, "capacity": 0, "monthly_growth_pct": 5})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "forecast_growth", "--args", json.dumps({"current": 100, "monthly_growth_pct": 10, "months": 3, "model": "linear"})]) == 0
    ran = json.loads(capsys.readouterr().out)
    assert ran["ok"] is True
    assert ran["result"]["final_value"] == 130.0
