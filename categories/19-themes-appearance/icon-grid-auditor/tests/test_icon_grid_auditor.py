"""Unit tests for superai-icon-grid-auditor."""

from __future__ import annotations

import json

import pytest

from src.icon_grid_auditor import (
    PLUGIN_ID,
    audit_icon_set,
    audit_svg,
    handle_tool_call,
    icon_checklist,
    main,
    normalize_icon,
)

GOOD_ICON = (
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" '
    'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'
    '<circle cx="12" cy="12" r="9" />'
    '<path d="M12 8v4l3 2" />'
    "</svg>"
)

MESSY_ICON = (
    '<svg viewBox="2 0 20 18" fill="#112233" stroke="#ff0000" stroke-width="1.5" '
    'stroke-linecap="butt" stroke-linejoin="miter">'
    '<path d="M1 1 L10 10" stroke-width="3" style="opacity:0.9" transform="scale(1.1)" />'
    "</svg>"
)


def test_audit_good_icon_scores_100() -> None:
    res = audit_svg(GOOD_ICON, profile="ui_24")
    assert res["score"] == 100
    assert res["passed"] is True
    assert res["issues"] == []
    assert res["metrics"]["primitives"] == 2
    assert res["metrics"]["path_commands"] == 3


def test_audit_messy_icon_flags_expected_issues() -> None:
    res = audit_svg(MESSY_ICON, profile="ui_24")
    codes = {item["code"] for item in res["issues"]}
    assert "nonzero_origin" in codes
    assert "non_square_viewbox" in codes
    assert "mixed_stroke_width" in codes
    assert "hardcoded_color" in codes
    assert "inline_style" in codes
    assert "transform_present" in codes
    assert "missing_a11y" in codes
    assert res["score"] < 70


def test_audit_rejects_dtd_and_script_tags() -> None:
    with pytest.raises(ValueError):
        audit_svg('<!DOCTYPE svg><svg viewBox="0 0 24 24"></svg>')

    script_svg = '<svg viewBox="0 0 24 24"><script>alert(1)</script></svg>'
    res = audit_svg(script_svg)
    assert res["passed"] is False
    assert any(item["code"] == "unsafe_tag" for item in res["issues"])


def test_audit_invalid_xml_and_wrong_root() -> None:
    with pytest.raises(ValueError):
        audit_svg("<svg>")
    with pytest.raises(ValueError):
        audit_svg("<div></div>")


def test_audit_icon_set_detects_drift() -> None:
    other = (
        '<svg viewBox="0 0 16 16" fill="none" stroke="currentColor" '
        'stroke-width="1.5" stroke-linecap="butt" aria-hidden="true">'
        '<rect x="2" y="2" width="12" height="12" /></svg>'
    )
    report = audit_icon_set({"clock": GOOD_ICON, "box": other}, profile="ui_24")
    assert report["icon_count"] == 2
    assert report["consistent"] is False
    assert len(report["drift_warnings"]) >= 2


def test_normalize_icon_adds_title_and_current_color() -> None:
    out = normalize_icon(MESSY_ICON, profile="ui_24", title="Warning Mark", convert_colors=True)
    assert "currentColor" in out["svg"]
    assert "Warning Mark" in out["svg"]
    assert 'stroke-width="2"' in out["svg"]
    assert out["score_after"] > audit_svg(MESSY_ICON, profile="ui_24")["score"]


def test_normalize_icon_marks_aria_hidden_without_title() -> None:
    raw = '<svg fill="#333"><circle cx="12" cy="12" r="8"/></svg>'
    out = normalize_icon(raw, profile="compact_16", title=None, convert_colors=True)
    assert 'viewBox="0 0 16 16"' in out["svg"]
    assert 'aria-hidden="true"' in out["svg"]


def test_icon_checklist_and_tool_dispatch(capsys: pytest.CaptureFixture[str]) -> None:
    chk = icon_checklist("feature_32")
    assert chk["spec"]["grid_size"] == 32
    assert len(chk["rules"]) >= 4

    ok = handle_tool_call("audit_svg", {"svg": GOOD_ICON})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("nope", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
