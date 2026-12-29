"""Unit tests for superai-theme-hc-builder."""

from __future__ import annotations

import json

import pytest

from src.theme_hc_builder import (
    PLUGIN_ID,
    audit_forced_colors_css,
    build_hc_theme,
    emit_forced_colors_css,
    export_hc_stylesheet,
    handle_tool_call,
    main,
)


def test_build_hc_theme_light_and_dark_pass_aaa() -> None:
    for mode in ("light", "dark"):
        res = build_hc_theme(mode=mode, target_ratio=7.0)
        assert res["all_pass"] is True, f"{mode} failed: {res['ratios']}"
        assert res["min_contrast_ratio"] >= 7.0


def test_emit_forced_colors_css_uses_system_colors() -> None:
    fc = emit_forced_colors_css(prefix="a11y", preserve_swatch_selector=".swatch")
    css = fc["css"]
    assert "@media (forced-colors: active)" in css
    assert "CanvasText" in css
    assert "Highlight" in css
    assert "forced-color-adjust: none;" in css


def test_export_hc_stylesheet_combines_both_queries() -> None:
    out = export_hc_stylesheet(prefix="hc")
    assert out["light_min_contrast"] >= 7.0
    assert out["dark_min_contrast"] >= 7.0
    assert "@media (prefers-contrast: more)" in out["css"]
    assert "@media (forced-colors: active)" in out["css"]


def test_audit_forced_colors_css_clean_vs_risky() -> None:
    clean = export_hc_stylesheet()["css"]
    good = audit_forced_colors_css(clean)
    assert good["score"] == 100

    risky = (
        ".card { box-shadow: 0 4px 10px #000; } "
        ".a { forced-color-adjust: none; } .b { forced-color-adjust: none; } .c { forced-color-adjust: none; }"
    )
    bad = audit_forced_colors_css(risky)
    codes = {f["code"] for f in bad["findings"]}
    assert "missing_forced_colors_query" in codes
    assert "excessive_forced_color_adjust" in codes
    assert "shadow_without_border" in codes


def test_custom_brand_colors_tuned() -> None:
    res = build_hc_theme({"brand": "#94a3b8"}, mode="light", target_ratio=7.0)
    assert res["ratios"]["brand"] >= 7.0


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        build_hc_theme(mode="neon")
    with pytest.raises(ValueError):
        build_hc_theme(target_ratio=2.0)
    with pytest.raises(ValueError):
        build_hc_theme({"x": "not-hex"})
    with pytest.raises(ValueError):
        audit_forced_colors_css("")


def test_emit_without_swatch_override() -> None:
    fc = emit_forced_colors_css(preserve_swatch_selector="")
    assert "forced-color-adjust" not in fc["css"]


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("build_hc_theme", {"mode": "dark"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
