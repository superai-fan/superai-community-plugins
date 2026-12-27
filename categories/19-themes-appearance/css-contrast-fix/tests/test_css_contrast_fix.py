"""Unit tests for superai-css-contrast-fix."""

from __future__ import annotations

import json

import pytest

from src.css_contrast_fix import (
    PLUGIN_ID,
    autofix_css_contrast,
    contrast_ratio,
    fix_color_contrast,
    fix_palette_against_bg,
    handle_tool_call,
    main,
    pick_accessible_ink,
)


def test_fix_color_contrast_repairs_low_contrast_light_bg() -> None:
    res = fix_color_contrast("#94a3b8", "#ffffff", target_ratio=4.5)
    assert res["adjusted"] is True
    assert res["after_ratio"] >= 4.5
    assert res["direction_used"] == "darker"
    assert res["oklab_shift"] > 0.0


def test_fix_color_contrast_repairs_low_contrast_dark_bg() -> None:
    res = fix_color_contrast("#3b82f6", "#0f172a", target_ratio=7.0)
    assert res["adjusted"] is True
    assert res["after_ratio"] >= 7.0
    assert res["direction_used"] == "lighter"


def test_fix_color_contrast_noop_when_already_accessible() -> None:
    res = fix_color_contrast("#0f172a", "#ffffff", target_ratio=4.5)
    assert res["adjusted"] is False
    assert res["foreground_after"] == "#0f172a"
    assert res["direction_used"] == "none"


def test_fix_palette_against_bg_batch() -> None:
    pal = {"good": "#0f172a", "muted": "#cbd5e1", "link": "#60a5fa"}
    out = fix_palette_against_bg(pal, "#ffffff", target_ratio=4.5)
    assert out["total_tokens"] == 3
    assert out["adjusted_count"] == 2
    for hx in out["fixed_palette"].values():
        assert contrast_ratio(hx, "#ffffff") >= 4.5


def test_autofix_css_contrast_patches_failing_rules() -> None:
    css = ".bad { color: #cbd5e1; background-color: #ffffff; } .good { color: #0f172a; background: #ffffff; }"
    out = autofix_css_contrast(css, target_ratio=4.5)
    assert out["fix_count"] == 1
    assert out["fixes"][0]["selector"] == ".bad"
    assert "#cbd5e1" not in out["css"]
    assert "#0f172a" in out["css"]


def test_pick_accessible_ink() -> None:
    on_dark = pick_accessible_ink("#0f172a")
    assert on_dark["ink"] == "#ffffff"
    assert on_dark["grade"] == "AAA"

    on_light = pick_accessible_ink("#f8fafc")
    assert on_light["ink"] == "#0b0d10"
    assert on_light["grade"] == "AAA"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        fix_color_contrast("#fff", "#000", target_ratio=1.0)
    with pytest.raises(ValueError):
        fix_color_contrast("#fff", "#000", direction="sideways")
    with pytest.raises(ValueError):
        fix_palette_against_bg({}, "#fff")
    with pytest.raises(ValueError):
        autofix_css_contrast("   ")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("fix_color_contrast", {"foreground": "#cbd5e1", "background": "#ffffff"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
