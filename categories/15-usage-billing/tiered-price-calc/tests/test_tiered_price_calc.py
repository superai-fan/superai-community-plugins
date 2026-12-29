"""Unit tests for tiered-price-calc."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_invoice_total,
    calculate_proration,
    calculate_tiered_charge,
    handle_tool_call,
    preview_tier_migration,
)
from src.tiered_price_calc import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-tiered-price-calc"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "calculate_tiered_charge",
        "build_invoice_total",
        "calculate_proration",
        "preview_tier_migration",
    }


def test_graduated_pricing_exact():
    tiers = [
        {"up_to": 500, "unit_price": 0.05},
        {"up_to": 1000, "unit_price": 0.04},
        {"up_to": None, "unit_price": 0.02},
    ]
    res = calculate_tiered_charge(1200, model="graduated", tiers=tiers)
    # 500*0.05 + 500*0.04 + 200*0.02 = 25 + 20 + 4 = 49.00
    assert res["subtotal"] == pytest.approx(49.00)
    assert len(res["breakdown"]) == 3


def test_volume_and_stairstep_pricing():
    vol_tiers = [{"up_to": 500, "unit_price": 0.05}, {"up_to": None, "unit_price": 0.03}]
    vol = calculate_tiered_charge(1000, model="volume", tiers=vol_tiers)
    assert vol["subtotal"] == pytest.approx(30.00)

    pack_tiers = [{"up_to": 1000, "flat_fee": 29.0}, {"up_to": 5000, "flat_fee": 99.0}]
    pack = calculate_tiered_charge(1500, model="stairstep", tiers=pack_tiers)
    assert pack["subtotal"] == pytest.approx(99.00)


def test_hybrid_overage_pricing():
    res = calculate_tiered_charge(
        quantity=1400,
        model="hybrid_overage",
        base_fee=49.0,
        included_units=1000,
        overage_unit_price=0.05,
    )
    assert res["subtotal"] == pytest.approx(69.00)


def test_build_invoice_total_discounts_and_tax():
    res = build_invoice_total(
        subtotal=200.0,
        coupon_pct=10.0,
        coupon_fixed=30.0,
        proration_factor=0.5,
        tax_rate_pct=10.0,
    )
    # 200*0.5=100 -> -10%=90 -> -30=60 -> +10% tax=66
    assert res["total_due"] == pytest.approx(66.00)


def test_calculate_proration_upgrade_and_downgrade():
    up = calculate_proration(old_plan_price=30.0, new_plan_price=90.0, days_remaining=15, cycle_days=30)
    assert up["direction"] == "upgrade"
    assert up["net_amount_due"] == pytest.approx(30.00)

    down = calculate_proration(old_plan_price=90.0, new_plan_price=30.0, days_remaining=15, cycle_days=30)
    assert down["direction"] == "downgrade"
    assert down["credit_carryover"] == pytest.approx(30.00)


def test_preview_tier_migration_and_dispatch():
    plans = [
        {"name": "payg", "model": "volume", "tiers": [{"up_to": None, "unit_price": 0.08}]},
        {"name": "growth", "model": "hybrid_overage", "base_fee": 49.0, "included_units": 1000, "overage_unit_price": 0.02},
    ]
    res = handle_tool_call("preview_tier_migration", {"quantity": 1200, "plans": plans, "tax_rate_pct": 8.0})
    assert res["recommended_plan"] == "growth"
    assert res["max_savings_vs_highest"] > 0


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        calculate_tiered_charge(100, model="unknown")
    with pytest.raises(ValueError):
        calculate_tiered_charge(100, model="graduated", tiers=[])
    with pytest.raises(ValueError):
        calculate_proration(10, 20, days_remaining=40, cycle_days=30)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
