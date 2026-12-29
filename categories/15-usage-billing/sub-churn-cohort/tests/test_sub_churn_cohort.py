"""Unit tests for sub-churn-cohort."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_cohort_retention,
    calculate_ltv_cac_table,
    compute_mrr_waterfall,
    forecast_mrr_runrate,
    handle_tool_call,
)
from src.sub_churn_cohort import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-sub-churn-cohort"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "compute_mrr_waterfall",
        "build_cohort_retention",
        "calculate_ltv_cac_table",
        "forecast_mrr_runrate",
    }


def test_compute_mrr_waterfall_nrr_grr():
    periods = [
        {"month": "2026-10", "starting_mrr": 10000, "new_mrr": 2000, "expansion_mrr": 1500, "contraction_mrr": 300, "churn_mrr": 500},
        {"month": "2026-11", "new_mrr": 2500, "expansion_mrr": 1000, "contraction_mrr": 200, "churn_mrr": 400},
    ]
    res = compute_mrr_waterfall(periods)
    assert res["waterfall"][0]["ending_mrr_usd"] == pytest.approx(12700.0)
    assert res["waterfall"][0]["nrr_pct"] == pytest.approx(107.0)
    assert res["waterfall"][0]["grr_pct"] == pytest.approx(92.0)
    assert res["ending_arr_usd"] == pytest.approx(res["ending_mrr_usd"] * 12.0)


def test_build_cohort_retention_logo_and_revenue():
    snaps = [
        {"cohort_month": "2026-10", "active_month": "2026-10", "account_id": "a1", "mrr": 100},
        {"cohort_month": "2026-10", "active_month": "2026-10", "account_id": "a2", "mrr": 100},
        {"cohort_month": "2026-10", "active_month": "2026-11", "account_id": "a1", "mrr": 250},
    ]
    res = build_cohort_retention(snaps)
    c = res["cohorts"][0]
    assert c["logo_retention_pct"]["M+1"] == pytest.approx(50.0)
    # Net expansion pushes revenue retention > 100%.
    assert c["revenue_retention_pct"]["M+1"] == pytest.approx(125.0)


def test_calculate_ltv_cac_table():
    segs = [
        {"name": "enterprise", "arpu_usd": 500, "gross_margin_pct": 80, "monthly_churn_pct": 2, "cac_usd": 2000},
        {"name": "low_tier", "arpu_usd": 10, "gross_margin_pct": 60, "monthly_churn_pct": 15, "cac_usd": 80},
    ]
    res = calculate_ltv_cac_table(segs)
    by_name = {s["segment"]: s for s in res["segments"]}
    assert by_name["enterprise"]["health"] == "strong"
    assert by_name["enterprise"]["cac_payback_months"] == pytest.approx(5.0)
    assert by_name["low_tier"]["health"] == "needs_attention"


def test_forecast_mrr_runrate_and_dispatch():
    res = handle_tool_call(
        "forecast_mrr_runrate",
        {
            "starting_mrr_usd": 20000,
            "monthly_new_mrr_usd": 3000,
            "new_mrr_growth_pct": 5.0,
            "monthly_expansion_pct": 3.0,
            "monthly_churn_pct": 2.0,
            "months": 12,
        },
    )
    assert len(res["timeline"]) == 12
    assert res["ending_mrr_usd"] > 60000.0
    assert res["implied_nrr_monthly_pct"] == pytest.approx(101.0)


def test_quick_ratio_zero_loss_edge_case():
    res = compute_mrr_waterfall([{"starting_mrr": 1000, "new_mrr": 500, "churn_mrr": 0}])
    assert res["waterfall"][0]["quick_ratio"] == 999.0


def test_cohort_ignores_negative_offset():
    snaps = [
        {"cohort_month": "2026-10", "active_month": "2026-09", "account_id": "a1", "mrr": 50},
        {"cohort_month": "2026-10", "active_month": "2026-10", "account_id": "a1", "mrr": 100},
    ]
    res = build_cohort_retention(snaps)
    assert list(res["cohorts"][0]["logo_retention_pct"].keys()) == ["M+0"]


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        compute_mrr_waterfall([])
    with pytest.raises(ValueError):
        build_cohort_retention([])
    with pytest.raises(ValueError):
        calculate_ltv_cac_table([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
