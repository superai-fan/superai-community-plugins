"""Unit tests for css-color-scheme."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dual_theme_parity,
    build_theme_toggle_css,
    compile_light_dark_css,
    convert_legacy_vars_to_light_dark,
    handle_tool_call,
    main,
)


LIGHT_MAP = {"bg": "#ffffff", "fg": "#0f172a", "accent": "#4f46e5"}
DARK_MAP = {"bg": "#0f172a", "fg": "#e2e8f0", "accent": "#818cf8"}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-color-scheme"
    assert {t["name"] for t in TOOL_SPEC} == {
        "compile_light_dark_css",
        "audit_dual_theme_parity",
        "convert_legacy_vars_to_light_dark",
        "build_theme_toggle_css",
    }


def test_compile_light_dark_css_with_and_without_fallback() -> None:
    res = compile_light_dark_css(LIGHT_MAP, DARK_MAP, prefix="ui", include_legacy_fallback=True)
    css = res["css"]
    assert res["token_count"] == 3
    assert "light-dark(#ffffff, #0f172a)" in css
    assert "@media (prefers-color-scheme: dark)" in css
    assert '[data-theme="dark"]' in css
    assert "--ui-accent:" in css

    modern = compile_light_dark_css(LIGHT_MAP, DARK_MAP, include_legacy_fallback=False)
    assert "@media (prefers-color-scheme: dark)" not in modern["css"]


def test_audit_dual_theme_parity_sync_and_contrast() -> None:
    ok = audit_dual_theme_parity(LIGHT_MAP, DARK_MAP)
    assert ok["in_sync"] is True
    assert ok["contrast_checks"]["light"] > 15.0
    assert ok["contrast_checks"]["dark"] > 12.0

    bad = audit_dual_theme_parity({"bg": "#fff", "fg": "#ccc", "only-light": "#111"}, {"bg": "#000", "fg": "#111"})
    codes = {f["code"] for f in bad["findings"]}
    assert bad["in_sync"] is False
    assert "missing_in_dark" in codes
    assert "low_theme_contrast" in codes


def test_convert_legacy_vars_to_light_dark() -> None:
    legacy = """
    :root { --bg: #ffffff; --fg: #0f172a; --only: 4px; }
    @media (prefers-color-scheme: dark) {
      :root { --bg: #0f172a; --fg: #e2e8f0; }
    }
    """
    out = convert_legacy_vars_to_light_dark(legacy)
    assert out["paired_count"] == 2
    assert "--bg: light-dark(#ffffff, #0f172a);" in out["css"]
    assert "--only: 4px;" in out["css"]


def test_build_theme_toggle_css() -> None:
    res = build_theme_toggle_css("data-mode")
    assert ':root[data-mode="light"]' in res["css"]
    assert ':root[data-mode="dark"]' in res["css"]


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("build_theme_toggle_css", {})
    assert "color-scheme: light dark;" in res["css"]
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_dual_theme_parity", "--args", json.dumps({"light": LIGHT_MAP, "dark": DARK_MAP})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["in_sync"] is True


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compile_light_dark_css({}, DARK_MAP)
    with pytest.raises(ValueError):
        convert_legacy_vars_to_light_dark("   ")
    with pytest.raises(ValueError):
        convert_legacy_vars_to_light_dark(":root { color: red; }")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_prefix_and_custom_var_keys() -> None:
    res = compile_light_dark_css({"--raw": "#111"}, {"--raw": "#eee"}, prefix="ignored")
    assert "--raw: light-dark(#111, #eee);" in res["css"]
