"""Unit tests for superai-input-mask-format."""

from __future__ import annotations

import json
import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_input_mask,
    compile_input_mask,
    format_currency_value,
    handle_tool_call,
    validate_masked_value,
)
from src.input_mask_format import main


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-input-mask-format"
    assert [t["name"] for t in TOOL_SPEC] == [
        "compile_input_mask",
        "apply_input_mask",
        "validate_masked_value",
        "format_currency_value",
    ]


def test_compile_input_mask_numeric_and_mixed() -> None:
    num = compile_input_mask("999-9999")
    assert num["inputmode"] == "numeric"
    assert num["slot_count"] == 7
    assert num["placeholder"] == "___-____"

    mix = compile_input_mask("AAAA-9999")
    assert mix["inputmode"] == "text"
    assert mix["regex"] == r"^[A-Za-z][A-Za-z][A-Za-z][A-Za-z]\-\d\d\d\d$"


def test_apply_input_mask_complete_and_partial() -> None:
    full = apply_input_mask("ab12cd34", "AA-99-AA-99", uppercase=True)
    assert full["formatted"] == "AB-12-CD-34"
    assert full["complete"] is True

    part = apply_input_mask("202612", "9999-99-99")
    assert part["formatted"] == "2026-12"
    assert part["complete"] is False
    assert part["remaining_slots"] == 2


def test_validate_masked_value_presets() -> None:
    assert validate_masked_value("2026-12-26", preset="iso_date")["valid"] is True
    assert validate_masked_value("2026-13-40", preset="iso_date")["valid"] is False
    assert validate_masked_value("AB12-CD34-EF56", preset="license_key")["valid"] is True
    assert validate_masked_value("#2563eb", preset="hex_color")["valid"] is True
    assert validate_masked_value("K1A 0B1", preset="ca_postal")["valid"] is True


def test_validate_masked_value_custom_mask() -> None:
    assert validate_masked_value("AB-123", mask="AA-999")["valid"] is True
    bad = validate_masked_value("12-ABC", mask="AA-999")
    assert bad["valid"] is False
    assert bad["message_en"] and bad["message_zh"]


def test_format_currency_value_multi_locale() -> None:
    assert format_currency_value(12345.6, "USD")["formatted"] == "$12,345.60"
    assert format_currency_value(12345.6, "EUR")["formatted"] == "12.345,60 €"
    assert format_currency_value(12345.6, "JPY")["formatted"] == "¥12,346"
    assert format_currency_value(-99.5, "CNY")["formatted"] == "-¥99.50"


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="at least one slot"):
        compile_input_mask("----")
    with pytest.raises(ValueError, match="Unsupported currency"):
        format_currency_value(10, "XYZ")
    with pytest.raises(ValueError, match="Provide either"):
        validate_masked_value("123")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("format_currency_value", {"amount": 50, "currency": "GBP"})
    assert res["formatted"] == "£50.00"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    assert main(["--list-tools"]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["plugin_id"] == PLUGIN_ID
