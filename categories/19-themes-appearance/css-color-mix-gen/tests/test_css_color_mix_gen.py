"""Unit tests for superai-css-color-mix-gen."""

from __future__ import annotations

import json

import pytest

from src.css_color_mix_gen import (
    PLUGIN_ID,
    build_state_tokens,
    build_tint_shade_ramp,
    export_color_mix_css,
    handle_tool_call,
    main,
    mix_colors,
)


def test_mix_colors_oklch_and_srgb() -> None:
    ok = mix_colors("#2563eb", "#ffffff", base_pct=50, space="oklch")
    assert ok["color_mix"] == "color-mix(in oklch, #2563eb 50%, #ffffff)"
    assert ok["hex"].startswith("#")
    assert ok["hex"] != "#2563eb"

    sr = mix_colors("#000000", "#ffffff", base_pct=50, space="srgb")
    assert sr["hex"] == "#808080"


def test_mix_colors_endpoints() -> None:
    assert mix_colors("#10b981", "#000000", base_pct=100, space="srgb")["hex"] == "#10b981"
    assert mix_colors("#10b981", "#000000", base_pct=0, space="srgb")["hex"] == "#000000"


def test_build_state_tokens() -> None:
    res = build_state_tokens("#2563eb", name="Primary Action", space="oklch")
    assert res["name"] == "primary-action"
    assert set(res["tokens"].keys()) == {"base", "hover", "active", "subtle", "border", "ink"}
    assert res["tokens"]["ink"]["hex"] == "#ffffff"
    assert res["ink_contrast"] >= 4.5


def test_build_tint_shade_ramp() -> None:
    ramp = build_tint_shade_ramp("#0ea5e9", steps=4, space="oklch")
    assert len(ramp["tints"]) == 4
    assert len(ramp["shades"]) == 4
    assert ramp["tints"][0]["color_mix"].startswith("color-mix(in oklch")


def test_export_color_mix_css_progressive_enhancement() -> None:
    out = export_color_mix_css("#2563eb", name="brand", space="oklch")
    css = out["css"]
    assert ":root {" in css
    assert "@supports (color: color-mix(in oklch, white, black))" in css
    assert "--brand-hover: #" in css
    assert "--brand-hover: color-mix(" in css


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        mix_colors("#fff", "#000", space="cmyk")
    with pytest.raises(ValueError):
        mix_colors("#fff", "#000", base_pct=120)
    with pytest.raises(ValueError):
        mix_colors("not-hex", "#000")
    with pytest.raises(ValueError):
        build_tint_shade_ramp("#2563eb", steps=1)


def test_neutral_mix_handles_zero_chroma() -> None:
    res = mix_colors("#808080", "#2563eb", base_pct=50, space="oklch")
    assert res["hex"].startswith("#")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("mix_colors", {"base_hex": "#2563eb", "mix_hex": "#ffffff", "base_pct": 70})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
