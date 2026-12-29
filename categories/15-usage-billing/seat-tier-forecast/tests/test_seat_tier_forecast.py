"""Unit tests for seat-tier-forecast."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_variance_bands,
    compare_prepay_vs_monthly,
    detect_tier_cliffs,
    forecast_seat_spend,
    handle_tool_call,
)
from src.seat_tier_forecast import main


def _bands() -> list[dict]:
    return [
        {"name": "starter", "min_seats": 0, "seat_price_usd": 35.0, "platform_fee_usd": 0.0},
        {"name": "growth", "min_seats": 50, "seat_price_usd": 28.0, "platform_fee_usd": 200.0},
        {"name": "enterprise", "min_seats": 100, "seat_price_usd": 24.0, "platform_fee_usd": 500.0},
    ]


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-seat-tier-forecast"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "forecast_seat_spend",
        "compare_prepay_vs_monthly",
        "detect_tier_cliffs",
        "build_variance_bands",
    }


def test_forecast_seat_spend_crosses_cliff():
    res = forecast_seat_spend(initial_seats=40, months=12, monthly_hires=3, seat_price_usd=35.0, tier_bands=_bands())
    assert len(res["timeline"]) == 12
    assert res["ending_seats"] > 60
    assert len(res["cliff_events"]) >= 1
    assert res["total_horizon_spend_usd"] > 15_000.0


def test_forecast_zero_hires_attrition():
    res = forecast_seat_spend(initial_seats=100, months=6, monthly_hires=0, monthly_attrition_rate=0.05)
    assert res["ending_seats"] < 100


def test_compare_prepay_vs_monthly_savings():
    res = compare_prepay_vs_monthly(initial_seats=50, monthly_seat_price_usd=30.0, monthly_hires=3, annual_discount_pct=20.0)
    assert res["recommended"] == "annual_prepay"
    assert res["net_savings_usd"] > 0


def test_compare_prepay_overcommit_penalty():
    res = compare_prepay_vs_monthly(
        initial_seats=20,
        monthly_seat_price_usd=30.0,
        monthly_hires=0,
        annual_discount_pct=10.0,
        committed_seats=60,
    )
    assert res["recommended"] == "monthly_flex"
    assert res["unused_seat_months"] > 400


def test_detect_tier_cliffs():
    res = detect_tier_cliffs(current_seats=40, projected_seats=110, tier_bands=_bands())
    assert res["cliffs_crossed_count"] == 2
    assert res["cliffs"][0]["threshold_seats"] == 50
    assert res["cliffs"][1]["threshold_seats"] == 100


def test_build_variance_bands_and_dispatch():
    res = handle_tool_call(
        "build_variance_bands",
        {"initial_seats": 30, "base_monthly_hires": 5, "seat_price_usd": 25.0, "months": 12},
    )
    assert res["low_total_spend_usd"] < res["base_total_spend_usd"] < res["high_total_spend_usd"]
    assert res["ending_seats_band"]["low"] < res["ending_seats_band"]["high"]


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        forecast_seat_spend(10, months=0)
    with pytest.raises(ValueError):
        detect_tier_cliffs(10, 50, [])
    with pytest.raises(ValueError):
        compare_prepay_vs_monthly(0, 30.0)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
