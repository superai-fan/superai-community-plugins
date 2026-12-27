"""Unit tests for css-type-contrast."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_css_typography,
    audit_type_roles,
    check_wcag_text_rule,
    handle_tool_call,
    main,
    suggest_type_pairings,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-css-type-contrast"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_type_roles",
        "check_wcag_text_rule",
        "audit_css_typography",
        "suggest_type_pairings",
    }


def test_check_wcag_text_rule_normal_vs_large_bold() -> None:
    large_bold = check_wcag_text_rule(font_size_px=19, font_weight="bold", fg_hex="#767676", bg_hex="#ffffff")
    assert large_bold["is_large_text"] is True
    assert large_bold["passes_aa"] is True

    thin_small = check_wcag_text_rule(font_size_px=11, font_weight=200, fg_hex="#94a3b8", bg_hex="#ffffff", line_height=1.1)
    codes = {i["code"] for i in thin_small["issues"]}
    assert thin_small["passes_aa"] is False
    assert "wcag_aa_fail" in codes
    assert "tiny_font_size" in codes
    assert "thin_small_text" in codes
    assert "tight_line_height" in codes


def test_audit_type_roles_flags_small_body() -> None:
    res = audit_type_roles([
        {"name": "body-sm", "font_size_px": 12, "font_weight": 400, "fg_hex": "#0f172a", "bg_hex": "#ffffff"},
    ])
    assert any(i["code"] == "small_body_text" for i in res["issues"])


def test_suggest_type_pairings_both_themes_score_100() -> None:
    for theme in ("light", "dark"):
        res = suggest_type_pairings(theme=theme)
        assert res["audit"]["passed"] is True
        assert res["audit"]["score"] == 100


def test_audit_css_typography_parses_rem_and_color() -> None:
    css = """
    p { font-size: 1rem; font-weight: 400; line-height: 1.5; color: #0f172a; }
    .tiny { font-size: 10px; font-weight: 300; color: #cbd5e1; }
    """
    res = audit_css_typography(css, default_bg_hex="#ffffff")
    assert res["role_count"] == 2
    assert res["passed"] is False
    assert any(i["code"] == "wcag_aa_fail" for i in res["issues"])


def test_audit_css_typography_empty_rules_safe() -> None:
    res = audit_css_typography(".box { margin: 8px; }")
    assert res["role_count"] == 0
    assert res["passed"] is True


def test_handle_tool_call_and_cli_roundtrip(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("suggest_type_pairings", {"theme": "dark"})
    assert res["theme"] == "dark"
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    assert main(["--tool", "check_wcag_text_rule", "--args", '{"font_size_px": 16, "fg_hex": "#0f172a", "bg_hex": "#ffffff"}']) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["passes_aaa"] is True


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        check_wcag_text_rule(0, "#000", "#fff")
    with pytest.raises(ValueError):
        check_wcag_text_rule(16, "bad", "#fff")
    with pytest.raises(ValueError):
        check_wcag_text_rule(16, "#000", "#fff", font_weight=50)
    with pytest.raises(ValueError):
        audit_type_roles([])
    with pytest.raises(ValueError):
        suggest_type_pairings(theme="solarized")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})
