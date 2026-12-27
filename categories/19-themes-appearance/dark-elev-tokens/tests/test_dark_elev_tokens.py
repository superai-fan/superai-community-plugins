"""Unit tests for superai-dark-elev-tokens."""

from __future__ import annotations

import json

import pytest

from src.dark_elev_tokens import (
    PLUGIN_ID,
    compare_surface_modes,
    export_elevation_css,
    generate_glass_layer,
    generate_surface_tokens,
    handle_tool_call,
    main,
)


def test_generate_surface_tokens_all_modes_pass_aa() -> None:
    for mode in ("light", "dark", "high_contrast"):
        res = generate_surface_tokens(mode=mode, tint_hex="#2563eb")
        assert len(res["levels"]) == 6
        assert res["all_pass_aa"] is True
        assert res["min_text_contrast"] >= 7.0


def test_generate_glass_layer_includes_supports_fallback() -> None:
    glass = generate_glass_layer(mode="dark", blur_px=20, saturate_pct=180, class_name="sheet")
    css = glass["css"]
    assert "backdrop-filter: blur(20px) saturate(180%);" in css
    assert "@supports not (backdrop-filter: blur(1px))" in css
    assert glass["fallback_hex"] in css


def test_export_elevation_css_contains_all_modes() -> None:
    out = export_elevation_css(prefix="elev", blur_px=14)
    css = out["css"]
    assert "--elev-e0:" in css
    assert "--elev-border-e5:" in css
    assert '[data-theme="dark"]' in css
    assert '[data-theme="high_contrast"]' in css


def test_compare_surface_modes_structure() -> None:
    comp = compare_surface_modes("#0ea5e9")
    assert set(comp["modes"].keys()) == {"light", "dark", "high_contrast"}
    assert len(comp["modes"]["dark"]["hex_ramp"]) == 6
    assert comp["modes"]["high_contrast"]["all_pass_aa"] is True


def test_dark_mode_elevated_levels_distinct() -> None:
    toks = generate_surface_tokens(mode="dark", tint_hex=None)
    hexes = {lvl["hex"] for lvl in toks["levels"]}
    assert len(hexes) == 6


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        generate_surface_tokens(mode="sunset")
    with pytest.raises(ValueError):
        generate_surface_tokens(tint_hex="not-hex")
    with pytest.raises(ValueError):
        generate_glass_layer(blur_px=2)
    with pytest.raises(ValueError):
        generate_glass_layer(saturate_pct=300)


def test_high_contrast_has_strong_border() -> None:
    hc = generate_surface_tokens(mode="high_contrast")
    assert "0.95" in hc["levels"][5]["hairline_border"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("generate_surface_tokens", {"mode": "dark"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
