"""Unit tests for superai-dark-mode-mapper."""

from __future__ import annotations

import json

import pytest

from src.dark_mode_mapper import (
    DEFAULT_LIGHT_PALETTE,
    PLUGIN_ID,
    audit_elevation_contrast,
    export_dual_theme_css,
    generate_elevation_ramp,
    handle_tool_call,
    main,
    map_light_to_dark,
)


def test_elevation_ramp_increases_luminance_monotonically() -> None:
    for style in ("slate", "neutral", "zinc", "oled", "midnight"):
        ramp = generate_elevation_ramp(style=style)
        lums = [ramp["surfaces"][f"bg-{i}"]["luminance"] for i in range(5)]
        assert lums == sorted(lums)
        assert lums[0] < lums[-1]


def test_elevation_ramp_brand_tint_and_invalid_args() -> None:
    tinted = generate_elevation_ramp(style="neutral", brand_tint="#10b981", tint_strength=0.15)
    assert tinted["base_saturation"] > 0.0

    with pytest.raises(ValueError):
        generate_elevation_ramp(style="neon_purple")
    with pytest.raises(ValueError):
        generate_elevation_ramp(tint_strength=0.9)


def test_map_light_to_dark_enforces_wcag_ratios() -> None:
    res = map_light_to_dark(DEFAULT_LIGHT_PALETTE, style="slate")
    assert res["mappings"]["text-primary"]["contrast_vs_bg2"] >= 7.0
    assert res["mappings"]["text-muted"]["contrast_vs_bg2"] >= 4.5
    assert res["mappings"]["primary"]["contrast_vs_bg2"] >= 4.5
    assert res["mappings"]["danger"]["contrast_vs_bg2"] >= 4.5
    assert res["mappings"]["border"]["contrast_vs_bg2"] >= 3.0


def test_map_custom_palette_preserves_semantic_keys() -> None:
    custom = {"text-primary": "#111827", "accent": "#4f46e5", "border-subtle": "#cbd5e1"}
    res = map_light_to_dark(custom, style="midnight")
    assert "accent" in res["dark_palette"]
    assert "bg-0" in res["dark_palette"]
    assert res["mappings"]["accent"]["role"] == "accent"


def test_audit_elevation_contrast_matrix() -> None:
    dark = map_light_to_dark(style="slate")["dark_palette"]
    audit = audit_elevation_contrast(dark, min_text_ratio=4.5)
    assert audit["total_checks"] == 5 * 8
    assert audit["pass_rate_pct"] >= 80.0


def test_audit_elevation_contrast_invalid_input() -> None:
    with pytest.raises(ValueError):
        audit_elevation_contrast({})
    with pytest.raises(ValueError):
        audit_elevation_contrast({"text": "#ffffff"})


def test_export_dual_theme_css_output() -> None:
    out = export_dual_theme_css(style="zinc", prefix="ui", include_media_query=True)
    css = out["css"]
    assert ":root {" in css
    assert '[data-theme="dark"]' in css
    assert "@media (prefers-color-scheme: dark)" in css
    assert "--ui-bg-0:" in css


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("map_light_to_dark", {"style": "oled"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
