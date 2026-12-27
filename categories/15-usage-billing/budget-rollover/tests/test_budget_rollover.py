"""Unit tests for budget-rollover."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_expiry_alerts,
    compare_rollover_policies,
    handle_tool_call,
    plan_cross_team_transfers,
    simulate_quarterly_rollover,
)
from src.budget_rollover import main

SAMPLE_QUARTERS = [
    {"quarter": "Q1", "allocation_usd": 10000.0, "actual_spend_usd": 6000.0},
    {"quarter": "Q2", "allocation_usd": 10000.0, "actual_spend_usd": 12000.0},
    {"quarter": "Q3", "allocation_usd": 10000.0, "actual_spend_usd": 9000.0},
    {"quarter": "Q4", "allocation_usd": 10000.0, "actual_spend_usd": 10500.0},
]


def test_simulate_quarterly_rollover_caps_carry() -> None:
    res = simulate_quarterly_rollover(SAMPLE_QUARTERS, rollover_pct=50.0, max_carry_pct_of_next=25.0)
    assert res["plugin_id"] == PLUGIN_ID
    q1 = res["schedule"][0]
    assert q1["remaining_usd"] == pytest.approx(4000.0)
    assert q1["carry_out_usd"] == pytest.approx(2000.0)
    assert q1["expired_usd"] == pytest.approx(2000.0)
    q2 = res["schedule"][1]
    assert q2["available_usd"] == pytest.approx(12000.0)
    assert q2["overspend_usd"] == pytest.approx(0.0)


def test_simulate_rollover_no_year_end_expiry() -> None:
    res = simulate_quarterly_rollover(
        [{"quarter": "Q1", "allocation_usd": 5000.0, "actual_spend_usd": 3000.0}],
        rollover_pct=100.0,
        max_carry_pct_of_next=50.0,
        expire_at_year_end=False,
    )
    assert res["summary"]["ending_carry_usd"] == pytest.approx(2000.0)
    assert res["summary"]["total_expired_usd"] == 0.0


def test_plan_cross_team_transfers_matches_surplus_to_deficit() -> None:
    teams = [
        {"team_id": "core", "budget_usd": 10000.0, "projected_spend_usd": 6000.0},
        {"team_id": "ml-lab", "budget_usd": 8000.0, "projected_spend_usd": 10500.0},
        {"team_id": "web", "budget_usd": 5000.0, "projected_spend_usd": 5200.0},
    ]
    res = plan_cross_team_transfers(teams, donor_reserve_pct=10.0)
    assert res["total_transferred_usd"] == pytest.approx(2700.0)
    assert res["uncovered_deficit_usd"] == pytest.approx(0.0)
    assert res["remaining_transferable_surplus_usd"] == pytest.approx(300.0)


def test_audit_expiry_alerts_severities() -> None:
    res = audit_expiry_alerts(
        [
            {"pool_id": "burn-fast", "remaining_usd": 1000.0, "current_daily_burn_usd": 100.0},
            {"pool_id": "at-risk", "remaining_usd": 5000.0, "current_daily_burn_usd": 50.0},
        ],
        days_remaining_in_quarter=20,
        critical_expiry_usd=2000.0,
    )
    by_id = {a["pool_id"]: a for a in res["alerts"]}
    assert by_id["burn-fast"]["severity"] == "ok"
    assert by_id["at-risk"]["severity"] == "critical"
    assert by_id["at-risk"]["projected_expiry_usd"] == pytest.approx(4000.0)


def test_compare_rollover_policies_picks_lowest_inefficiency() -> None:
    res = compare_rollover_policies(SAMPLE_QUARTERS)
    assert res["policy_count"] == 4
    best = res["recommended_policy"]
    assert all(best["combined_inefficiency_usd"] <= r["combined_inefficiency_usd"] for r in res["results"])


def test_audit_expiry_zero_days_left() -> None:
    res = audit_expiry_alerts([{"pool_id": "end", "remaining_usd": 500.0, "current_daily_burn_usd": 100.0}], days_remaining_in_quarter=0)
    assert res["alerts"][0]["projected_expiry_usd"] == pytest.approx(500.0)
    assert res["alerts"][0]["severity"] == "critical"


def test_validation_errors_including_empty_policies() -> None:
    with pytest.raises(ValueError, match="non-empty"):
        simulate_quarterly_rollover([])
    with pytest.raises(ValueError, match="non-empty"):
        plan_cross_team_transfers([])
    with pytest.raises(ValueError, match="Duplicate"):
        plan_cross_team_transfers([{"team_id": "a", "budget_usd": 10}, {"team_id": "a", "budget_usd": 20}])
    with pytest.raises(ValueError, match="non-empty"):
        compare_rollover_policies(SAMPLE_QUARTERS, candidate_policies=[])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("simulate_quarterly_rollover", {"quarters": SAMPLE_QUARTERS})
    assert out["plugin_id"] == PLUGIN_ID
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
