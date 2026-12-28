"""Unit tests for superai-palettes-harmony."""

from __future__ import annotations

import json

import pytest

from src.palettes_harmony import (
    HARMONY_ANGLES,
    PLUGIN_ID,
    compare_all_harmonies,
    export_harmony_css,
    generate_harmony_scheme,
    handle_tool_call,
    main,
    pair_accent_with_surface,
)


def test_generate_all_schemes_in_oklch_and_hsl() -> None:
    for scheme, angles in HARMONY_ANGLES.items():
        ok = generate_harmony_scheme("#2563eb", scheme=scheme, space="oklch")
        assert ok["swatch_count"] == len(angles)
        assert ok["swatches"][0]["hex"].startswith("#")
        hs = generate_harmony_scheme("#2563eb", scheme=scheme, space="hsl")
        assert hs["swatch_count"] == len(angles)


def test_analogous_spread_override() -> None:
    narrow = generate_harmony_scheme("#2563eb", scheme="analogous", spread_deg=15.0)
    wide = generate_harmony_scheme("#2563eb", scheme="analogous", spread_deg=45.0)
    assert narrow["swatches"][0]["hue_offset_deg"] == -15.0
    assert wide["swatches"][2]["hue_offset_deg"] == 45.0
    assert narrow["swatches"][0]["hex"] != wide["swatches"][0]["hex"]


def test_pair_accent_with_surface_picks_readable_ink() -> None:
    dark_accent = pair_accent_with_surface("#1e3a8a")
    assert dark_accent["recommended_ink"] == "#ffffff"
    assert dark_accent["ink_contrast"] >= 7.0

    bright_accent = pair_accent_with_surface("#fde047")
    assert bright_accent["recommended_ink"] == "#0b0d10"
    assert bright_accent["ink_contrast"] >= 7.0


def test_compare_all_harmonies_covers_six_schemes() -> None:
    res = compare_all_harmonies("#10b981", space="oklch")
    assert set(res["schemes"].keys()) == set(HARMONY_ANGLES.keys())
    assert len(res["schemes"]["complementary"]) == 2
    assert len(res["schemes"]["tetradic"]) == 4


def test_export_harmony_css_output() -> None:
    out = export_harmony_css("#2563eb", scheme="split_complementary", prefix="brand")
    css = out["css"]
    assert "--brand-primary:" in css
    assert "--brand-primary-ink:" in css
    assert '[data-theme="dark"]' in css


def test_monochromatic_distinct_lightness() -> None:
    mono = generate_harmony_scheme("#2563eb", scheme="monochromatic", space="oklch")
    hexes = {sw["hex"] for sw in mono["swatches"]}
    assert len(hexes) == 4


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_harmony_scheme("#2563eb", scheme="pentagram")
    with pytest.raises(ValueError):
        generate_harmony_scheme("#2563eb", space="cmyk")
    with pytest.raises(ValueError):
        generate_harmony_scheme("#2563eb", spread_deg=5.0)
    with pytest.raises(ValueError):
        pair_accent_with_surface("bad-hex")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("generate_harmony_scheme", {"seed": "#6366f1", "scheme": "triadic"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
