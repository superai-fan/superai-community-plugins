"""Unit tests for superai-css-anim-budget."""

from __future__ import annotations

import json

import pytest

from src.css_anim_budget import (
    PLUGIN_ID,
    audit_animation_css,
    classify_css_property,
    evaluate_frame_budget,
    handle_tool_call,
    main,
    suggest_reduced_motion_patch,
)


def test_classify_css_property_tiers() -> None:
    assert classify_css_property("transform")["gpu_friendly"] is True
    assert classify_css_property("opacity")["tier"] == "compositor"
    assert classify_css_property("left")["tier"] == "layout"
    assert "translateX" in classify_css_property("left")["alternative"]
    assert classify_css_property("box-shadow")["tier"] == "paint"


def test_audit_animation_css_clean_compositor() -> None:
    css = """
    @keyframes fade { from { opacity: 0; transform: translateY(8px); } to { opacity: 1; transform: translateY(0); } }
    .card { transition: transform 180ms ease, opacity 180ms ease; }
    @media (prefers-reduced-motion: reduce) { .card { transition-duration: 1ms; } }
    """
    res = audit_animation_css(css)
    assert res["score"] == 100
    assert res["has_reduced_motion"] is True
    assert res["counts"]["layout_props"] == 0


def test_audit_animation_css_flags_thrashing_and_missing_reduced() -> None:
    css = """
    @keyframes slide { from { left: 0; box-shadow: 0 0 10px #000; } to { left: 100px; } }
    .panel { transition: all 300ms ease; animation: slide 2s infinite; }
    """
    res = audit_animation_css(css)
    codes = {f["code"] for f in res["findings"]}
    assert "keyframe_layout_thrash" in codes
    assert "keyframe_paint_cost" in codes
    assert "transition_all" in codes
    assert "missing_reduced_motion" in codes
    assert "infinite_animation" in codes
    assert res["score"] < 55


def test_suggest_reduced_motion_patch() -> None:
    patch = suggest_reduced_motion_patch([".hero", ".drawer"], duration_ms=1)
    assert "@media (prefers-reduced-motion: reduce)" in patch["css"]
    assert ".hero, .drawer" in patch["css"]
    assert "animation-duration: 1ms !important;" in patch["css"]


def test_evaluate_frame_budget_statuses() -> None:
    smooth = evaluate_frame_budget(target_fps=60, compositor_count=4)
    assert smooth["status"] == "smooth"
    jank = evaluate_frame_budget(target_fps=120, layout_count=3)
    assert jank["status"] == "jank_risk"


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        audit_animation_css("  ")
    with pytest.raises(ValueError):
        classify_css_property("")
    with pytest.raises(ValueError):
        suggest_reduced_motion_patch(duration_ms=200)
    with pytest.raises(ValueError):
        evaluate_frame_budget(target_fps=90)


def test_audit_flags_will_change_all() -> None:
    css = ".x { will-change: all; }"
    res = audit_animation_css(css)
    assert any(f["code"] == "will_change_all" for f in res["findings"])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    ok = handle_tool_call("classify_css_property", {"property": "width"})
    assert ok["ok"] is True
    assert ok["plugin"] == PLUGIN_ID

    err = handle_tool_call("unknown", {})
    assert err["ok"] is False

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
