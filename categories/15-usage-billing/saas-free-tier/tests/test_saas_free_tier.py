"""Unit tests for saas-free-tier."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_free_quota_caps,
    handle_tool_call,
    model_freemium_economics,
    simulate_abuse_mitigation,
    sweep_conversion_rates,
)
from src.saas_free_tier import main


def test_model_freemium_economics_sustainable() -> None:
    res = model_freemium_economics(
        monthly_active_free_users=50_000,
        free_cogs_per_user_usd=0.30,
        conversion_rate_pct=4.0,
        paid_arpu_usd=39.0,
        paid_cogs_per_user_usd=8.0,
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["health"] == "sustainable"
    assert res["net_gross_profit_usd"] > 40_000.0
    assert res["breakeven_conversion_pct"] is not None and res["breakeven_conversion_pct"] < 4.0


def test_model_freemium_burning_cash() -> None:
    res = model_freemium_economics(
        monthly_active_free_users=50_000,
        free_cogs_per_user_usd=1.50,
        conversion_rate_pct=1.0,
        paid_arpu_usd=29.0,
        paid_cogs_per_user_usd=9.0,
    )
    assert res["health"] == "burning_cash"
    assert res["net_gross_profit_usd"] < 0.0


def test_sweep_conversion_rates_monotonic() -> None:
    res = sweep_conversion_rates(monthly_active_free_users=10_000, free_cogs_per_user_usd=0.4, conversion_rates_pct=[1.0, 3.0, 6.0])
    assert res["scenario_count"] == 3
    profits = [s["net_gross_profit_usd"] for s in res["scenarios"]]
    assert profits[0] < profits[1] < profits[2]


def test_compare_free_quota_caps_picks_balanced() -> None:
    res = compare_free_quota_caps(monthly_active_free_users=20_000)
    assert res["recommended_cap"] == "balanced"
    assert len(res["caps"]) == 3


def test_simulate_abuse_mitigation_savings() -> None:
    res = simulate_abuse_mitigation(
        monthly_active_free_users=100_000,
        free_cogs_per_user_usd=0.20,
        abuse_user_share_pct=10.0,
        abuse_cogs_multiplier=5.0,
        block_rate_pct=75.0,
    )
    assert res["monthly_savings_usd"] == pytest.approx(7500.0)
    assert res["annual_savings_usd"] == pytest.approx(90_000.0)


def test_zero_conversion_sets_cac_none() -> None:
    res = model_freemium_economics(monthly_active_free_users=1000, free_cogs_per_user_usd=0.5, conversion_rate_pct=0.0)
    assert res["implied_free_tier_cac_usd"] is None
    assert res["paid_revenue_usd"] == 0.0


def test_validation_errors_including_empty_lists() -> None:
    with pytest.raises(ValueError, match="abuse_cogs_multiplier"):
        model_freemium_economics(1000, 0.2, abuse_cogs_multiplier=0.5)
    with pytest.raises(ValueError, match="non-empty"):
        sweep_conversion_rates(1000, 0.2, conversion_rates_pct=[])
    with pytest.raises(ValueError, match="non-empty"):
        compare_free_quota_caps(1000, candidate_caps=[])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("model_freemium_economics", {"monthly_active_free_users": 5000, "free_cogs_per_user_usd": 0.2})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
