"""Unit tests for saas-annual-disc."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_segment_discounts,
    compare_monthly_vs_annual,
    handle_tool_call,
    project_cohort_cashflow,
    sweep_annual_discounts,
)
from src.saas_annual_disc import main


def test_compare_monthly_vs_annual_advantage() -> None:
    res = compare_monthly_vs_annual(
        monthly_price_usd=100.0,
        monthly_churn_pct=5.0,
        annual_discount_pct=20.0,
        annual_renewal_pct=80.0,
        cac_usd=500.0,
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["recommended_billing"] == "annual"
    assert res["annual_price_usd"] == pytest.approx(960.0)
    assert res["day1_cash_advantage_usd"] == pytest.approx(860.0)
    assert res["annual_plan"]["cac_payback_months"] == 0.0
    assert res["monthly_plan"]["cac_payback_months"] is not None and res["monthly_plan"]["cac_payback_months"] > 5.0


def test_compare_steep_discount_favors_monthly() -> None:
    res = compare_monthly_vs_annual(
        monthly_price_usd=100.0,
        monthly_churn_pct=1.0,
        annual_discount_pct=60.0,
        annual_renewal_pct=50.0,
    )
    assert res["recommended_billing"] == "monthly"
    assert res["npv_delta_usd"] < 0.0


def test_sweep_annual_discounts_finds_best() -> None:
    res = sweep_annual_discounts(monthly_price_usd=100.0, discount_pcts=[0.0, 10.0, 20.0, 30.0])
    assert len(res["scenarios"]) == 4
    best = res["best_scenario"]
    assert all(best["blended_npv_gp_usd"] >= s["blended_npv_gp_usd"] for s in res["scenarios"])


def test_project_cohort_cashflow_frontloaded() -> None:
    res = project_cohort_cashflow(cohort_customers=100, monthly_price_usd=100.0, annual_share_pct=50.0, annual_discount_pct=20.0, months=12)
    assert res["annual_customers"] == 50
    assert res["schedule"][0]["annual_prepay_cash_usd"] == pytest.approx(48000.0)
    assert res["schedule"][1]["annual_prepay_cash_usd"] == 0.0
    assert res["schedule"][-1]["cumulative_cash_usd"] == pytest.approx(res["total_collected_usd"])


def test_analyze_segment_discounts_totals() -> None:
    segs = [
        {"segment": "smb", "customers": 100, "monthly_price_usd": 49.0, "monthly_churn_pct": 8.0, "annual_renewal_pct": 65.0},
        {"segment": "enterprise", "customers": 10, "monthly_price_usd": 1200.0, "monthly_churn_pct": 1.5, "annual_renewal_pct": 92.0},
    ]
    res = analyze_segment_discounts(segs)
    assert res["segment_count"] == 2
    assert res["total_day1_cash_usd"] > 0.0
    assert res["total_npv_gp_usd"] > 0.0


def test_zero_price_handles_payback_none() -> None:
    res = compare_monthly_vs_annual(monthly_price_usd=0.0)
    assert res["monthly_plan"]["cac_payback_months"] is None
    assert res["annual_plan"]["cac_payback_months"] is None


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="between 0 and 90.0"):
        compare_monthly_vs_annual(monthly_price_usd=100.0, annual_discount_pct=95.0)
    with pytest.raises(ValueError, match="non-empty"):
        sweep_annual_discounts(monthly_price_usd=100.0, discount_pcts=[])
    with pytest.raises(ValueError, match="non-empty"):
        analyze_segment_discounts([])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compare_monthly_vs_annual", {"monthly_price_usd": 99.0})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
