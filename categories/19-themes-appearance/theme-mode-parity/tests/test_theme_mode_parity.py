"""Unit tests for theme-mode-parity."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_mode_parity,
    diff_theme_modes,
    export_tri_mode_css,
    handle_tool_call,
    main,
    synthesize_high_contrast,
)


LIGHT = {"bg": "#ffffff", "text": "#0f172a", "border": "#cbd5e1", "accent": "#2563eb"}
DARK = {"bg": "#0f172a", "text": "#e2e8f0", "border": "#475569", "accent": "#60a5fa"}
HIGH = {"bg": "#ffffff", "text": "#000000", "border": "#000000", "accent": "#0000cc"}


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-theme-mode-parity"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_mode_parity",
        "diff_theme_modes",
        "synthesize_high_contrast",
        "export_tri_mode_css",
    }


def test_audit_mode_parity_clean_passes_100() -> None:
    res = audit_mode_parity(LIGHT, DARK, HIGH)
    assert res["all_in_sync"] is True
    assert res["coverage_pct"] == 100.0
    assert res["passed"] is True
    assert res["score"] == 100
    assert res["contrasts"]["high_contrast"] == 21.0


def test_audit_mode_parity_flags_missing_and_low_hc() -> None:
    res = audit_mode_parity(
        {"bg": "#fff", "text": "#111", "extra": "#abc"},
        {"bg": "#000", "text": "#eee"},
        {"bg": "#fff", "text": "#777"},
    )
    codes = {f["code"] for f in res["findings"]}
    assert res["all_in_sync"] is False
    assert res["passed"] is False
    assert "missing_mode_key" in codes
    assert "hc_below_aaa" in codes


def test_diff_theme_modes_reports_delta() -> None:
    diff = diff_theme_modes({"a": "#111", "b": "#222"}, {"b": "#333", "c": "#444"})
    assert diff["added"] == ["c"]
    assert diff["removed"] == ["a"]
    assert diff["changed"] == [{"key": "b", "from": "#222", "to": "#333"}]


def test_synthesize_high_contrast_light_and_dark() -> None:
    hc_light = synthesize_high_contrast(LIGHT, polarity="light")
    assert hc_light["text_bg_contrast"] == 21.0
    assert hc_light["high_contrast"]["border"] == "#000000"
    hc_dark = synthesize_high_contrast(DARK, polarity="dark")
    assert hc_dark["text_bg_contrast"] == 21.0
    assert hc_dark["high_contrast"]["bg"] == "#000000"


def test_export_tri_mode_css_sections() -> None:
    out = export_tri_mode_css(LIGHT, DARK, HIGH, prefix="app")
    css = out["css"]
    assert "--app-bg: #ffffff;" in css
    assert "@media (prefers-color-scheme: dark)" in css
    assert "@media (prefers-contrast: more)" in css
    assert '[data-contrast="high"]' in css


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("synthesize_high_contrast", {"base_tokens": LIGHT})
    assert res["text_bg_contrast"] == 21.0
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "audit_mode_parity", "--args", json.dumps({"light": LIGHT, "dark": DARK, "high_contrast": HIGH})]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passed"] is True


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_mode_parity({}, DARK, HIGH)
    with pytest.raises(ValueError):
        diff_theme_modes({}, DARK)
    with pytest.raises(ValueError):
        synthesize_high_contrast(LIGHT, polarity="auto")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
