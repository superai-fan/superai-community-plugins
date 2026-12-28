"""Tests for money-decimal-kit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import money_decimal_kit as mod


def test_manifest_strict_v2() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category",
        "execution_mode", "compat", "license", "intent_tags",
        "summary_en", "summary_zh", "homepage", "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-money-decimal-kit"
    assert manifest["category"] == "工具与能力"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_money_round_calc_exact_no_float_drift() -> None:
    res = mod.money_round_calc("sum", ["0.1", "0.2"], currency="USD")
    assert res["exact_raw"] == "0.3"
    assert res["result"] == "0.30"

    jpy = mod.money_round_calc("round", ["1234.5"], currency="JPY", rounding="HALF_UP")
    assert jpy["result"] == "1235"


def test_split_amount_largest_remainder() -> None:
    eq = mod.split_amount("100.00", currency="USD", shares=3)
    assert eq["allocations"] == ["33.34", "33.33", "33.33"]
    assert eq["sum_check"] == "100.00"

    weighted = mod.split_amount("10.00", currency="CNY", weights=[1, 2, 3])
    assert weighted["sum_check"] == "10.00"


def test_convert_currency_fx_table() -> None:
    rates = {"USD": "1.0", "EUR": "0.90", "JPY": "150.0"}
    res = mod.convert_currency("90.00", "EUR", ["USD", "JPY"], rates=rates, base_currency="USD")
    assert res["conversions"]["USD"]["amount"] == "100.00"
    assert res["conversions"]["JPY"]["amount"] == "15000"


def test_calc_tax_vat_exclusive_and_inclusive() -> None:
    excl = mod.calc_tax_vat("100.00", "0.13", inclusive=False, currency="CNY")
    assert excl["tax"] == "13.00" and excl["gross"] == "113.00"

    incl = mod.calc_tax_vat("113.00", "0.13", inclusive=True, currency="CNY")
    assert incl["net"] == "100.00" and incl["tax"] == "13.00"


def test_amortize_loan_zero_balance() -> None:
    res = mod.amortize_loan("12000.00", "0.06", months=12, method="equal_payment", currency="USD")
    assert res["schedule"][-1]["remaining_balance"] == "0.00"
    assert len(res["schedule"]) == 12

    ep = mod.amortize_loan("12000.00", "0.06", months=12, method="equal_principal", currency="USD")
    assert ep["schedule"][-1]["remaining_balance"] == "0.00"


def test_error_handling_and_envelope() -> None:
    assert mod.handle_tool("money_round_calc", {"operation": "divide", "amounts": ["10", "0"]})["ok"] is False
    assert mod.handle_tool("calc_tax_vat", {"amount": "100", "tax_rate": "1.5"})["ok"] is False
    assert mod.handle_tool("split_amount", {"total": "10"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    ok = mod.handle_tool("money_round_calc", {"operation": "sum", "amounts": ["1.25", "2.75"]})
    assert ok["ok"] is True
    assert ok["plugin_id"] == mod.PLUGIN_ID
    assert ok["tool"] == "money_round_calc"


def test_cli_list_and_invoke(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"total": "10.00", "shares": 4})
    assert mod.main(["--tool", "split_amount", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["allocations"] == ["2.50", "2.50", "2.50", "2.50"]
