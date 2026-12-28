"""Tests for oncall-cost-calc plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import oncall_cost_calc as mod


def _shifts() -> list[dict]:
    return [
        {"responder": "alice", "hours": 10, "day_type": "weekday", "paged_hours": 1, "pages": 2},
        {"responder": "bob", "hours": 10, "day_type": "weekend", "paged_hours": 2, "pages": 1},
        {"responder": "carol", "hours": 8, "day_type": "holiday", "paged_hours": 1, "pages": 0},
    ]


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected_keys = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected_keys
    assert manifest["id"] == mod.PLUGIN_ID == "superai-oncall-cost-calc"
    assert manifest["category"] == "身份与通信"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_calculate_oncall_stipend_exact() -> None:
    res = mod.calculate_oncall_stipend(_shifts())
    assert res["payouts"]["alice"]["standby_pay"] == 100.0
    assert res["payouts"]["alice"]["overtime_pay"] == 60.0
    assert res["payouts"]["alice"]["page_bonus_pay"] == 30.0
    assert res["payouts"]["bob"]["standby_pay"] == 150.0
    assert res["payouts"]["bob"]["overtime_pay"] == 180.0
    assert res["payouts"]["carol"]["standby_pay"] == 160.0
    assert res["payouts"]["carol"]["overtime_pay"] == 120.0
    assert res["total_cost"] == 815.0


def test_check_budget_variance() -> None:
    under = mod.check_budget_variance(_shifts(), budget_cap=1000.0)
    assert under["over_budget"] is False
    assert under["utilization_pct"] == 81.5

    over = mod.check_budget_variance(_shifts(), budget_cap=500.0)
    assert over["over_budget"] is True
    assert over["variance"] == 315.0


def test_compute_equity_summary() -> None:
    eq = mod.compute_equity_summary(_shifts())
    assert eq["responder_count"] == 3
    assert round(sum(eq["payout_shares_pct"].values()), 1) == 100.0


def test_compare_compensation_policies() -> None:
    comp = mod.compare_compensation_policies(
        _shifts(),
        {
            "lean": {"standby_hourly_rate": 8.0, "overtime_hourly_rate": 50.0, "per_page_bonus": 10.0},
            "generous": {"standby_hourly_rate": 15.0, "overtime_hourly_rate": 80.0, "per_page_bonus": 25.0},
        },
    )
    assert comp["comparison"][0]["policy_name"] == "lean"
    assert comp["comparison"][1]["delta_from_lowest"] > 0


def test_render_payroll_markdown() -> None:
    md = mod.render_payroll_markdown(_shifts(), budget_cap=800.0, title="Dec Payout")
    assert "# Dec Payout" in md["content"]
    assert "| alice |" in md["content"]
    assert "Budget Cap:" in md["content"]


def test_validation_errors() -> None:
    assert mod.handle_tool("calculate_oncall_stipend", {"shifts": [{"responder": "a", "hours": 5, "day_type": "lunar"}]})["ok"] is False
    assert mod.handle_tool("check_budget_variance", {"shifts": _shifts(), "budget_cap": 0})["ok"] is False


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    assert mod.main(["--tool", "calculate_oncall_stipend", "--args", json.dumps({"shifts": _shifts()})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["total_cost"] == 815.0
