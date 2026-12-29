"""Tests for unit-fx-calculator plugin."""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import unit_fx_calculator as mod


def test_manifest_valid() -> None:
    manifest_path = Path(__file__).resolve().parents[1] / "superai-plugin.json"
    data = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert len(data) == 14
    assert data["id"] == mod.PLUGIN_ID == "superai-unit-fx-calculator"
    assert data["category"] == "工具与能力"
    assert data["execution_mode"] == "cloud_mcp"
    assert data["license"] == "MIT"
    assert data["zero_trust_verified"] is True


def test_calc_math_basic_and_functions() -> None:
    r1 = mod.handle_tool("calc_math", {"expression": "(3 + 5) * 2 - 4 / 2"})
    assert r1["ok"] is True
    assert r1["result"]["value"] == 14.0

    r2 = mod.handle_tool("calc_math", {"expression": "sqrt(144) + factorial(5)"})
    assert r2["ok"] is True
    assert r2["result"]["value"] == 132.0

    r3 = mod.handle_tool("calc_math", {"expression": "sin(pi / 2)"})
    assert r3["ok"] is True
    assert math.isclose(r3["result"]["value"], 1.0, rel_tol=1e-9)


def test_calc_math_blocks_unsafe_syntax() -> None:
    assert mod.handle_tool("calc_math", {"expression": "open('x')"})["ok"] is False
    assert mod.handle_tool("calc_math", {"expression": "2 ** 5000"})["ok"] is False
    assert mod.handle_tool("calc_math", {"expression": "factorial(500)"})["ok"] is False
    assert mod.handle_tool("calc_math", {"expression": "1 + True"})["ok"] is False
    assert mod.handle_tool("calc_math", {"expression": "a + b"})["ok"] is False


def test_convert_unit_all_categories() -> None:
    assert math.isclose(
        mod.handle_tool("convert_unit", {"value": 1, "from_unit": "km", "to_unit": "m"})["result"]["value"],
        1000.0,
    )
    assert math.isclose(
        mod.handle_tool("convert_unit", {"value": 1, "from_unit": "kg", "to_unit": "g"})["result"]["value"],
        1000.0,
    )
    assert math.isclose(
        mod.handle_tool("convert_unit", {"value": 100, "from_unit": "C", "to_unit": "F"})["result"]["value"],
        212.0,
    )
    assert math.isclose(
        mod.handle_tool("convert_unit", {"value": 1, "from_unit": "GiB", "to_unit": "MiB"})["result"]["value"],
        1024.0,
    )
    assert math.isclose(
        mod.handle_tool("convert_unit", {"value": 2, "from_unit": "h", "to_unit": "min"})["result"]["value"],
        120.0,
    )


def test_convert_unit_errors() -> None:
    assert mod.handle_tool("convert_unit", {"value": 1, "from_unit": "km", "to_unit": "kg"})["ok"] is False
    assert mod.handle_tool("convert_unit", {"value": 1, "from_unit": "foo", "to_unit": "bar"})["ok"] is False
    assert mod.handle_tool("convert_unit", {"value": True, "from_unit": "m", "to_unit": "cm"})["ok"] is False


def test_convert_currency_and_custom_rates() -> None:
    res = mod.handle_tool("convert_currency", {"amount": 100, "from_currency": "USD", "to_currency": "CNY"})
    assert res["ok"] is True
    assert res["result"]["value"] == 720.0
    assert res["result"]["rate_source"] == "offline_static_reference"

    custom = mod.handle_tool(
        "convert_currency",
        {"amount": 100, "from_currency": "USD", "to_currency": "EUR", "custom_rates": {"EUR": 0.9}},
    )
    assert custom["ok"] is True
    assert custom["result"]["value"] == 90.0
    assert custom["result"]["rate_source"] == "offline_reference_with_custom_overrides"

    assert mod.handle_tool("convert_currency", {"amount": 10, "from_currency": "USD", "to_currency": "ZZZ"})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == mod.PLUGIN_ID
    assert len(listed["tools"]) == 3

    code = mod.main(["--tool", "calc_math", "--args", json.dumps({"expression": "2**10"})])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["result"]["value"] == 1024
