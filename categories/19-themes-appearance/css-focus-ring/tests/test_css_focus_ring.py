"""Unit tests for css-focus-ring."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_focus_contrast,
    derive_focus_pair,
    export_focus_tokens,
    generate_focus_ring_css,
    handle_tool_call,
    main,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-focus-ring"
    assert {t["name"] for t in TOOL_SPEC} == {
        "generate_focus_ring_css",
        "audit_focus_contrast",
        "derive_focus_pair",
        "export_focus_tokens",
    }


def test_derive_focus_pair_achieves_3_to_1_on_both_surfaces() -> None:
    pair = derive_focus_pair("#facc15", light_bg="#ffffff", dark_bg="#0f172a")
    assert pair["light"]["contrast_vs_bg"] >= 3.0
    assert pair["dark"]["contrast_vs_bg"] >= 3.0
    indigo = derive_focus_pair("#1e1b4b", light_bg="#ffffff", dark_bg="#0f172a")
    assert indigo["light"]["contrast_vs_bg"] >= 3.0
    assert indigo["dark"]["contrast_vs_bg"] >= 3.0


def test_audit_focus_contrast_pass_and_fail() -> None:
    bad = audit_focus_contrast("#e2e8f0", halo_hex="#ffffff", light_bg="#ffffff", dark_bg="#0f172a")
    assert bad["passes_light"] is False
    assert bad["passes_dark"] is True
    assert bad["passed_all"] is False
    good = audit_focus_contrast("#3b82f6", halo_hex="#ffffff", light_bg="#ffffff", dark_bg="#0f172a")
    assert good["passed_all"] is True
    assert good["issues"] == []


def test_generate_focus_ring_css_contains_dual_layer_and_forced_colors() -> None:
    res = generate_focus_ring_css("#2563eb", width_px=2.0, offset_px=2.0, halo_px=4.0)
    css = res["css"]
    assert ":focus-visible" in css
    assert "outline:" in css
    assert "box-shadow:" in css
    assert "@media (forced-colors: active)" in css
    assert '[data-theme="dark"]' in css


def test_export_focus_tokens_structure() -> None:
    out = export_focus_tokens("#4f46e5", error_hex="#dc2626")
    assert out["primary_contrast"]["light"] >= 3.0
    assert out["primary_contrast"]["dark"] >= 3.0
    assert out["error_contrast"]["light"] >= 3.0
    assert out["error_contrast"]["dark"] >= 3.0
    assert "focus" in out["tokens"]
    assert "--focus-error:" in out["css_vars"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("derive_focus_pair", {"brand_hex": "#0ea5e9"})
    assert res["light"]["contrast_vs_bg"] >= 3.0
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_focus_contrast", "--args", '{"ring_hex": "#3b82f6"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed_all"] is True


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        derive_focus_pair("not-hex")
    with pytest.raises(ValueError):
        audit_focus_contrast("#3b82f6", min_ratio=0.5)
    with pytest.raises(ValueError):
        generate_focus_ring_css("#2563eb", width_px=12.0)
    with pytest.raises(ValueError):
        generate_focus_ring_css("#2563eb", selector="a { color: red }")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_shorthand_three_digit_hex_supported() -> None:
    res = audit_focus_contrast("#38f", light_bg="#fff", dark_bg="#000")
    assert res["ring_hex"] == "#3388ff"
    assert res["passed_all"] is True
