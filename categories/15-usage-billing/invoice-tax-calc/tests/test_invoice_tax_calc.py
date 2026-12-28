"""Unit tests for invoice-tax-calc."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_line_tax,
    calculate_regional_invoice,
    compare_rounding_modes,
    convert_invoice_currency,
    handle_tool_call,
)
from src.invoice_tax_calc import main


def test_metadata_and_tool_spec():
    assert PLUGIN_ID == "superai-invoice-tax-calc"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "calculate_line_tax",
        "calculate_regional_invoice",
        "convert_invoice_currency",
        "compare_rounding_modes",
    }


def test_exclusive_and_inclusive_tax():
    exc = calculate_line_tax([{"description": "api", "amount": 100}], tax_rate_pct=20, mode="exclusive")
    assert exc["net_total"] == pytest.approx(100.0)
    assert exc["tax_total"] == pytest.approx(20.0)
    assert exc["gross_total"] == pytest.approx(120.0)

    inc = calculate_line_tax([{"description": "api", "amount": 120}], tax_rate_pct=20, mode="inclusive")
    assert inc["net_total"] == pytest.approx(100.0)
    assert inc["tax_total"] == pytest.approx(20.0)


def test_regional_invoice_reverse_charge():
    b2c = calculate_regional_invoice("DE", [{"amount": 100}], b2b_valid_tax_id=False)
    assert b2c["reverse_charge_applied"] is False
    assert b2c["invoice"]["gross_total"] == pytest.approx(119.0)

    b2b = calculate_regional_invoice("DE", [{"amount": 100}], b2b_valid_tax_id=True, domestic_supply=False)
    assert b2b["reverse_charge_applied"] is True
    assert b2b["invoice"]["tax_total"] == 0.0


def test_domestic_supply_skips_reverse_charge():
    dom = calculate_regional_invoice("DE", [{"amount": 100}], b2b_valid_tax_id=True, domestic_supply=True)
    assert dom["reverse_charge_applied"] is False
    assert dom["invoice"]["tax_total"] == pytest.approx(19.0)


def test_convert_invoice_currency_detects_drift():
    lines = [{"description": "a", "amount": "1.00"}, {"description": "b", "amount": "1.00"}, {"description": "c", "amount": "1.00"}]
    res = convert_invoice_currency(lines, "USD", "EUR", fx_rate=0.335)
    assert res["converted_sum_of_lines"] == pytest.approx(1.02)
    assert res["converted_total_direct"] == pytest.approx(1.01)
    assert res["rounding_drift"] == pytest.approx(0.01)


def test_compare_rounding_modes_and_dispatch():
    lines = [{"amount": "0.10"}, {"amount": "0.30"}]
    res = handle_tool_call("compare_rounding_modes", {"lines": lines, "tax_rate_pct": 5.0})
    assert res["half_up_tax_total"] >= res["half_even_tax_total"]


def test_per_line_tax_rate_override():
    lines = [
        {"description": "std", "amount": 100, "tax_rate_pct": 20},
        {"description": "exempt", "amount": 50, "tax_rate_pct": 0},
    ]
    res = calculate_line_tax(lines, tax_rate_pct=10)
    assert res["tax_total"] == pytest.approx(20.0)


def test_errors_and_cli(capsys):
    with pytest.raises(ValueError):
        calculate_line_tax([], 10)
    with pytest.raises(ValueError):
        calculate_regional_invoice("ZZ-NOPE", [{"amount": 10}])
    with pytest.raises(ValueError):
        convert_invoice_currency([{"amount": 10}], "USD", "EUR", fx_rate=0)
    with pytest.raises(ValueError):
        handle_tool_call("missing", {})

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
