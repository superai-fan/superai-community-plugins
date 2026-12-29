"""Unit tests for saas-seat-trueup."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_renewal_commit,
    calculate_seat_trueup,
    compare_trueup_methods,
    handle_tool_call,
    reconcile_account_trueups,
)
from src.saas_seat_trueup import main


def test_calculate_seat_trueup_hwm_with_grace_and_rebate() -> None:
    res = calculate_seat_trueup(
        committed_seats=100,
        monthly_active_seats=[100, 110, 130, 120],
        annual_seat_price="120.00",
        billing_method="high_water_mark",
        grace_seats=5,
        volume_rebate_pct="10.0",
    )
    assert res["plugin_id"] == PLUGIN_ID
    assert res["billable_overage_seats"] == "25.00"
    assert res["gross_trueup_usd"] == "3000.00"
    assert res["volume_rebate_usd"] == "300.00"
    assert res["net_trueup_due_usd"] == "2700.00"


def test_calculate_seat_trueup_tiered_overage() -> None:
    res = calculate_seat_trueup(
        committed_seats=50,
        monthly_active_seats=[80],
        annual_seat_price="100.00",
        overage_tiers=[
            {"up_to_seats": 10, "unit_price": "100.00"},
            {"up_to_seats": 25, "unit_price": "80.00"},
            {"up_to_seats": None, "unit_price": "60.00"},
        ],
    )
    # 10*100 + 15*80 + 5*60 = 1000 + 1200 + 300 = 2500
    assert res["gross_trueup_usd"] == "2500.00"


def test_calculate_seat_trueup_credit_below_commit() -> None:
    res = calculate_seat_trueup(
        committed_seats=100,
        monthly_active_seats=[80, 80],
        annual_seat_price="50.00",
        billing_method="average_monthly",
        allow_credit_below_commit=True,
    )
    assert res["credit_memo_usd"] == "1000.00"
    assert res["net_trueup_due_usd"] == "-1000.00"


def test_compare_trueup_methods_spread() -> None:
    res = compare_trueup_methods(
        committed_seats=100,
        monthly_active_seats=[100, 100, 140, 120],
        annual_seat_price="100.00",
    )
    assert len(res["methods"]) == 3
    by_m = {m["billing_method"]: m["net_trueup_due_usd"] for m in res["methods"]}
    assert by_m["high_water_mark"] == "4000.00"
    assert by_m["average_monthly"] == "1500.00"
    assert by_m["ending_seats"] == "2000.00"
    assert res["max_spread_usd"] == "2500.00"


def test_calculate_renewal_commit() -> None:
    res = calculate_renewal_commit(
        monthly_active_seats=[80, 90, 110, 100],
        annual_seat_price="100.00",
        growth_buffer_pct="10.0",
        commit_discount_pct="15.0",
    )
    # avg(peak=110, ending=100)=105 * 1.1 = 115.5 -> ceil 116
    assert res["recommended_commit_seats"] == 116
    assert res["discounted_unit_price"] == "85.00"


def test_reconcile_account_trueups() -> None:
    res = reconcile_account_trueups(
        [
            {"account_id": "acme", "committed_seats": 50, "monthly_active_seats": [60], "annual_seat_price": "100.00"},
            {"account_id": "beta", "committed_seats": 50, "monthly_active_seats": [40], "annual_seat_price": "100.00", "allow_credit_below_commit": True},
        ]
    )
    assert res["account_count"] == 2
    assert res["total_net_trueup_usd"] == "0.00"
    assert res["total_credits_usd"] == "1000.00"


def test_validation_errors_including_empty_tiers() -> None:
    with pytest.raises(ValueError, match="billing_method"):
        calculate_seat_trueup(10, [10], "100", billing_method="bad")
    with pytest.raises(ValueError, match="non-empty"):
        calculate_seat_trueup(10, [], "100")
    with pytest.raises(ValueError, match="non-empty"):
        calculate_seat_trueup(10, [20], "100", overage_tiers=[])
    with pytest.raises(ValueError, match="Duplicate"):
        reconcile_account_trueups(
            [
                {"account_id": "dup", "committed_seats": 10, "monthly_active_seats": [10], "annual_seat_price": "10"},
                {"account_id": "dup", "committed_seats": 10, "monthly_active_seats": [10], "annual_seat_price": "10"},
            ]
        )
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})


def test_handle_tool_call_and_cli_list_tools(capsys: pytest.CaptureFixture[str]) -> None:
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("calculate_seat_trueup", {"committed_seats": 10, "monthly_active_seats": [15], "annual_seat_price": "100"})
    assert out["net_trueup_due_usd"] == "500.00"
    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
