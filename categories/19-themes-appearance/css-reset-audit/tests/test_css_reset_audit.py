"""Unit tests for superai-css-reset-audit."""

from __future__ import annotations

import json

import pytest

from src.css_reset_audit import (
    PLUGIN_ID,
    audit_cascade_layers,
    audit_css_reset,
    generate_modern_reset,
    handle_tool_call,
    lint_layer_order,
    main,
)


def test_generate_modern_reset_passes_own_audit() -> None:
    gen = generate_modern_reset(use_layer=True, layer_name="reset")
    assert gen["audit_score"] == 100
    assert "@layer reset, tokens, base, components, utilities;" in gen["css"]
    assert "text-wrap: balance;" in gen["css"]


def test_audit_css_reset_flags_missing_and_a11y_error() -> None:
    bad = "* { margin: 0; padding: 0; } button { outline: none; }"
    res = audit_css_reset(bad)
    codes = {f["code"] for f in res["findings"]}
    assert "missing_box_sizing" in codes
    assert "universal_margin_padding_zero" in codes
    assert "outline_removed_no_focus_visible" in codes
    assert res["score"] < 60


def test_lint_layer_order_valid_and_inverted() -> None:
    good = lint_layer_order(["reset", "tokens", "base", "components", "utilities"])
    assert good["valid"] is True

    bad = lint_layer_order(["utilities", "base", "base"])
    assert bad["valid"] is False
    assert bad["duplicates"] == ["base"]
    assert len(bad["issues"]) == 2


def test_audit_cascade_layers_detects_unlayered_override() -> None:
    css = """
    @layer reset, base, utilities;
    @layer reset { body { margin: 0; } }
    .oops { color: red; }
    """
    res = audit_cascade_layers(css)
    assert res["declared_order"] == ["reset", "base", "utilities"]
    assert res["layered_block_count"] == 1
    assert res["unlayered_block_count"] == 1
    assert any(f["code"] == "unlayered_override" for f in res["findings"])


def test_audit_cascade_layers_clean() -> None:
    css = "@layer reset, base; @layer reset { body { margin: 0; } }"
    res = audit_cascade_layers(css)
    assert res["order_valid"] is True
    assert res["unlayered_block_count"] == 0


def test_generate_reset_without_layer() -> None:
    gen = generate_modern_reset(use_layer=False, include_balance_headings=False)
    assert "@layer" not in gen["css"]
    assert "text-wrap: balance;" not in gen["css"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_css_reset("")
    with pytest.raises(ValueError):
        audit_cascade_layers("   ")
    with pytest.raises(ValueError):
        lint_layer_order([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("lint_layer_order", {"layers": ["reset", "base"]})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
