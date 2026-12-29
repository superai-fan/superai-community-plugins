"""Unit tests for superai-syntax-theme-lab."""

from __future__ import annotations

import json

import pytest

from src.syntax_theme_lab import (
    PLUGIN_ID,
    SYNTAX_PRESETS,
    audit_syntax_theme,
    export_syntax_theme,
    get_syntax_preset,
    handle_tool_call,
    main,
    tune_comment_contrast,
)


def test_all_syntax_presets_pass_wcag_contrast() -> None:
    for preset_name in SYNTAX_PRESETS:
        loaded = get_syntax_preset(preset_name)
        assert loaded["audit"]["contrast_pass"] is True, f"{preset_name} failed: {loaded['audit']['contrast_failures']}"


def test_audit_flags_low_contrast_comment_and_cvd_diff() -> None:
    bad_tokens = {
        "background": "#121722",
        "foreground": "#e2e8f0",
        "comment": "#262f3f",
        "diff_add": "#58a54c",
        "diff_remove": "#d94646",
    }
    audit = audit_syntax_theme(tokens=bad_tokens, min_comment_ratio=3.0)
    assert audit["contrast_pass"] is False
    assert "comment" in audit["contrast_failures"]
    assert audit["cvd_warning_count"] >= 1


def test_tune_comment_contrast_lifts_dark_comment() -> None:
    tuned = tune_comment_contrast("#2a3240", "#121722", target_ratio=4.5)
    assert tuned["adjusted"] is True
    assert tuned["after_ratio"] >= 4.5
    assert tuned["after"] != tuned["before"]


def test_tune_comment_contrast_noop_when_already_passing() -> None:
    tuned = tune_comment_contrast("#e2e8f0", "#121722", target_ratio=4.5)
    assert tuned["adjusted"] is False
    assert tuned["after"] == "#e2e8f0"


def test_export_syntax_theme_css_and_json() -> None:
    css = export_syntax_theme(preset="midnight_slate", export_format="css", prefix="code")
    assert "--code-keyword:" in css["output"]
    assert ".tok-comment {" in css["output"]
    assert "font-style: italic;" in css["output"]

    js = export_syntax_theme(preset="ocean_paper", export_format="json", name="Paper Copy")
    parsed = json.loads(js["output"])
    assert parsed["name"] == "Paper Copy"
    assert parsed["type"] == "light"
    assert len(parsed["tokenColors"]) == 7


def test_invalid_preset_format_and_missing_bg() -> None:
    with pytest.raises(ValueError):
        get_syntax_preset("missing_theme")
    with pytest.raises(ValueError):
        audit_syntax_theme(tokens={"keyword": "#ffffff"})
    with pytest.raises(ValueError):
        export_syntax_theme(export_format="xml")


def test_audit_detects_light_variant_automatically() -> None:
    audit = audit_syntax_theme(tokens={"background": "#fafafa", "foreground": "#111111"})
    assert audit["variant"] == "light"
    assert audit["contrast_pass"] is True


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("get_syntax_preset", {"preset": "nordic_frost"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
