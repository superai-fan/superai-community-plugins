"""Unit tests for credit-burn-alert."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_grant_portfolio,
    calculate_optimal_burn_pace,
    generate_burn_alerts,
    handle_tool_call,
    project_credit_runway,
)
from src.credit_burn_alert import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-credit-burn-alert"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "project_credit_runway",
        "audit_grant_portfolio",
        "calculate_optimal_burn_pace",
        "generate_burn_alerts",
    }


def test_project_runway_linear_early_exhaustion():
    res = project_credit_runway(1000, daily_burn_usd=100, days_until_expiry=30, model="linear", as_of_date="2026-12-01")
    assert res["exhausts_before_expiry"] is True
    assert res["runway_days"] == 10
    assert res["projected_exhaustion_date"] == "2026-12-11"


def test_project_runway_exponential_vs_seasonal():
    exp = project_credit_runway(5000, 100, 40, model="exponential", monthly_growth_rate=0.5)
    sea = project_credit_runway(5000, 100, 40, model="seasonal", weekend_factor=0.3)
    assert exp["projected_spent_usd"] > sea["projected_spent_usd"]


def test_project_expiring_waste():
    res = project_credit_runway(3000, daily_burn_usd=50, days_until_expiry=20)
    assert res["exhausts_before_expiry"] is False
    assert res["projected_unused_at_expiry_usd"] == pytest.approx(2000.0)


def test_calculate_optimal_burn_pace():
    res = calculate_optimal_burn_pace(remaining_usd=1500, days_until_expiry=30, current_daily_burn_usd=30)
    assert res["target_daily_burn_usd"] == pytest.approx(50.0)
    assert res["daily_pace_delta_usd"] == pytest.approx(-20.0)


def test_audit_grant_portfolio():
    grants = [
        {"id": "g_empty", "remaining_usd": 0, "daily_burn_usd": 50, "days_until_expiry": 20},
        {"id": "g_fast", "remaining_usd": 500, "daily_burn_usd": 100, "days_until_expiry": 30},
        {"id": "g_waste", "remaining_usd": 5000, "daily_burn_usd": 50, "days_until_expiry": 30},
        {"id": "g_good", "remaining_usd": 1000, "daily_burn_usd": 32, "days_until_expiry": 30},
    ]
    res = audit_grant_portfolio(grants)
    assert res["status_counts"] == {"exhausted": 1, "early_exhaustion": 1, "expiring_waste": 1, "on_track": 1}


def test_generate_burn_alerts_and_dispatch():
    grants = [
        {"id": "g1", "remaining_usd": 0, "daily_burn_usd": 20, "days_until_expiry": 10},
        {"id": "g2", "remaining_usd": 4000, "daily_burn_usd": 20, "days_until_expiry": 20},
    ]
    res = handle_tool_call("generate_burn_alerts", {"grants": grants})
    assert res["alert_count"] == 2
    assert res["alerts"][0]["severity"] == "critical"


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        project_credit_runway(100, 10, days_until_expiry=0)
    with pytest.raises(ValueError):
        project_credit_runway(100, 10, 10, model="invalid")
    with pytest.raises(ValueError):
        audit_grant_portfolio([])
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
