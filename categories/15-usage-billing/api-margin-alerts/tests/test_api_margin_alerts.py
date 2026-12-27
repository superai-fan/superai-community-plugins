"""Unit tests for api-margin-alerts."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_whale_concentration,
    evaluate_tenant_margins,
    handle_tool_call,
    recommend_pricing_fixes,
    simulate_portfolio_repricing,
)
from src.api_margin_alerts import main

SAMPLE_TENANTS = [
    {
        "tenant_id": "whale-neg",
        "plan_tier": "pro",
        "revenue_usd": 500.0,
        "ai_cogs_usd": 620.0,
        "compute_cogs_usd": 120.0,
        "support_cogs_usd": 60.0,
        "api_calls": 250000,
    },
    {
        "tenant_id": "growth-thin",
        "plan_tier": "growth",
        "revenue_usd": 1000.0,
        "ai_cogs_usd": 450.0,
        "compute_cogs_usd": 200.0,
        "support_cogs_usd": 50.0,
        "api_calls": 100000,
    },
    {
        "tenant_id": "steady-ok",
        "plan_tier": "growth",
        "revenue_usd": 800.0,
        "ai_cogs_usd": 200.0,
        "compute_cogs_usd": 100.0,
        "support_cogs_usd": 20.0,
        "api_calls": 40000,
    },
    {
        "tenant_id": "enterprise-hi",
        "plan_tier": "enterprise",
        "revenue_usd": 2000.0,
        "ai_cogs_usd": 300.0,
        "compute_cogs_usd": 150.0,
        "support_cogs_usd": 50.0,
        "api_calls": 80000,
    },
]


def test_evaluate_tenant_margins_classifies_and_blends() -> None:
    res = evaluate_tenant_margins(SAMPLE_TENANTS, target_margin_pct=65.0, warning_margin_pct=40.0)
    assert res["plugin_id"] == PLUGIN_ID
    assert res["portfolio"]["tenant_count"] == 4
    assert res["portfolio"]["total_revenue_usd"] == pytest.approx(4300.0)
    assert res["portfolio"]["total_cogs_usd"] == pytest.approx(2320.0)
    assert res["portfolio"]["negative_margin_loss_usd"] == pytest.approx(300.0)
    assert res["portfolio"]["severity_counts"] == {
        "critical": 1,
        "warning": 1,
        "watch": 1,
        "healthy": 1,
    }
    assert res["tenants"][0]["tenant_id"] == "whale-neg"
    assert res["tenants"][0]["gross_margin_pct"] == pytest.approx(-60.0)


def test_evaluate_zero_revenue_tenant_is_critical() -> None:
    res = evaluate_tenant_margins(
        [{"tenant_id": "free-abuse", "revenue_usd": 0.0, "ai_cogs_usd": 42.5}]
    )
    row = res["tenants"][0]
    assert row["gross_margin_pct"] is None
    assert row["severity"] == "critical"
    assert res["portfolio"]["negative_margin_loss_usd"] == pytest.approx(42.5)


def test_detect_whale_concentration_flags_subsidized_whale() -> None:
    many = SAMPLE_TENANTS + [
        {"tenant_id": f"small-{i}", "revenue_usd": 50.0, "ai_cogs_usd": 10.0, "api_calls": 1000}
        for i in range(6)
    ]
    res = detect_whale_concentration(many, top_percent=10.0, high_risk_share_pct=30.0)
    assert res["top_k_count"] == 1
    assert res["top_cogs_tenants"] == ["whale-neg"]
    assert res["whale_profiles"][0]["subsidy_risk"] is True
    assert "low_margin_whale_present" in res["risk_flags"]
    assert res["cogs_gini"] > 0.4


def test_detect_whale_concentration_all_zero_metrics() -> None:
    res = detect_whale_concentration(
        [
            {"tenant_id": "a", "revenue_usd": 0.0},
            {"tenant_id": "b", "revenue_usd": 0.0},
        ]
    )
    assert res["cogs_top_share_pct"] == 0.0
    assert res["cogs_gini"] == 0.0
    assert res["concentration_risk"] == "low"


def test_recommend_pricing_fixes_calculates_exact_uplift() -> None:
    res = recommend_pricing_fixes(SAMPLE_TENANTS, target_margin_pct=60.0)
    assert res["flagged_count"] == 2
    top = res["recommendations"][0]
    assert top["tenant_id"] == "whale-neg"
    assert top["required_revenue_usd"] == pytest.approx(2000.0)
    assert top["monthly_uplift_needed_usd"] == pytest.approx(1500.0)
    assert top["recommended_action"] == "reprice_immediately_and_add_cap"


def test_simulate_portfolio_repricing_targeted_cohort() -> None:
    res = simulate_portfolio_repricing(
        SAMPLE_TENANTS,
        price_uplift_pct=25.0,
        cogs_reduction_pct=10.0,
        churn_rate_pct=10.0,
        only_below_margin_pct=40.0,
    )
    assert res["affected_tenants"] == 2
    assert res["delta"]["gross_profit_usd"] > 0.0
    assert res["projected"]["gross_margin_pct"] > res["baseline"]["gross_margin_pct"]


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        evaluate_tenant_margins([])
    with pytest.raises(ValueError, match="Duplicate"):
        evaluate_tenant_margins(
            [
                {"tenant_id": "dup", "revenue_usd": 10},
                {"tenant_id": "dup", "revenue_usd": 20},
            ]
        )
    with pytest.raises(ValueError, match="warning_margin_pct"):
        evaluate_tenant_margins(SAMPLE_TENANTS, target_margin_pct=40.0, warning_margin_pct=60.0)
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    dispatched = handle_tool_call("evaluate_tenant_margins", {"tenants": SAMPLE_TENANTS})
    assert dispatched["portfolio"]["tenant_count"] == 4
    exit_code = main(["--list-tools"])
    assert exit_code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {tool["name"] for tool in payload["tools"]} == {
        "evaluate_tenant_margins",
        "detect_whale_concentration",
        "recommend_pricing_fixes",
        "simulate_portfolio_repricing",
    }
