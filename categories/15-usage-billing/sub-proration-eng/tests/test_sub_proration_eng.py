"""Unit tests for sub-proration-eng."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_plan_proration,
    calculate_seat_proration,
    handle_tool_call,
    preview_proration_schedule,
    simulate_multi_change_cycle,
)
from src.sub_proration_eng import main


def test_calculate_plan_proration_exact_midpoint_upgrade() -> None:
    res = calculate_plan_proration(
        period_start="2026-04-01T00:00:00Z",
        period_end="2026-05-01T00:00:00Z",
        change_at="2026-04-16T00:00:00Z",
        old_plan_price="100.00",
        new_plan_price="250.00",
        old_plan_name="Pro",
        new_plan_name="Scale",
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["change_type"] == "upgrade"
    assert res["remaining_fraction"] == "0.500000"
    assert res["unused_credit"] == "-50.00"
    assert res["prorated_new_charge"] == "125.00"
    assert res["net_amount_due"] == "75.00"
    assert res["credit_memo_balance"] == "0.00"


def test_calculate_plan_proration_downgrade_credit_memo() -> None:
    res = calculate_plan_proration(
        period_start="2026-04-01T00:00:00Z",
        period_end="2026-05-01T00:00:00Z",
        change_at="2026-04-16T00:00:00Z",
        old_plan_price="200.00",
        new_plan_price="80.00",
    )
    assert res["change_type"] == "downgrade"
    assert res["net_amount_due"] == "-60.00"
    assert res["amount_due_now"] == "0.00"
    assert res["credit_memo_balance"] == "60.00"


def test_calculate_seat_proration_adds_seats() -> None:
    res = calculate_seat_proration(
        period_start="2026-04-01T00:00:00Z",
        period_end="2026-05-01T00:00:00Z",
        change_at="2026-04-16T00:00:00Z",
        old_seats=5,
        new_seats=9,
        price_per_seat="29.99",
    )
    assert res["seat_delta"] == 4
    assert res["net_amount_due"] == "59.98"


def test_simulate_multi_change_cycle_segments() -> None:
    res = simulate_multi_change_cycle(
        period_start="2026-04-01T00:00:00Z",
        period_end="2026-05-01T00:00:00Z",
        initial_price="90.00",
        changes=[
            {"change_at": "2026-04-11T00:00:00Z", "new_price": "180.00", "label": "Upgrade"},
            {"change_at": "2026-04-21T00:00:00Z", "new_price": "120.00", "label": "Rightsize"},
        ],
    )
    assert res["segment_count"] == 3
    assert res["total_cycle_charge"] == "130.00"


def test_preview_proration_schedule() -> None:
    res = preview_proration_schedule(
        period_start="2026-04-01T00:00:00Z",
        period_end="2026-05-01T00:00:00Z",
        old_plan_price="100.00",
        new_plan_price="200.00",
        step_days=10,
    )
    assert res["preview_count"] == 3
    assert res["schedule"][0]["net_amount_due"] == "100.00"


def test_boundary_change_at_end_is_zero() -> None:
    res = calculate_plan_proration(
        period_start="2026-04-01T00:00:00Z",
        period_end="2026-05-01T00:00:00Z",
        change_at="2026-05-01T00:00:00Z",
        old_plan_price="100.00",
        new_plan_price="500.00",
    )
    assert res["remaining_seconds"] == 0
    assert res["net_amount_due"] == "0.00"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="after period_start"):
        calculate_plan_proration("2026-05-01T00:00:00Z", "2026-04-01T00:00:00Z", "2026-04-15T00:00:00Z", "10", "20")
    with pytest.raises(ValueError, match="within"):
        calculate_plan_proration("2026-04-01T00:00:00Z", "2026-05-01T00:00:00Z", "2026-06-01T00:00:00Z", "10", "20")
    with pytest.raises(ValueError, match="non-empty"):
        simulate_multi_change_cycle("2026-04-01T00:00:00Z", "2026-05-01T00:00:00Z", "100", [])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call(
        "calculate_plan_proration",
        {
            "period_start": "2026-04-01T00:00:00Z",
            "period_end": "2026-05-01T00:00:00Z",
            "change_at": "2026-04-16T00:00:00Z",
            "old_plan_price": "100",
            "new_plan_price": "200",
        },
    )
    assert out["net_amount_due"] == "50.00"
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
