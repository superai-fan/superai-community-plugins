"""Unit tests for mobile-a11y-tap."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_touch_targets,
    check_target_spacing,
    handle_tool_call,
    render_touch_heatmap_svg,
    score_thumb_zones,
)
from src.mobile_a11y_tap import main


def _good_elements() -> list[dict]:
    return [
        {"id": "primary_cta", "x": 20, "y": 730, "w": 350, "h": 52, "primary": True},
        {"id": "nav_home", "x": 24, "y": 650, "w": 48, "h": 48},
        {"id": "nav_settings", "x": 318, "y": 650, "w": 48, "h": 48},
    ]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mobile-a11y-tap"
    assert len(TOOL_SPEC) == 4
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_touch_targets",
        "score_thumb_zones",
        "check_target_spacing",
        "render_touch_heatmap_svg",
    }


def test_audit_touch_targets_clean_ios_and_material() -> None:
    assert audit_touch_targets(_good_elements(), standard="ios")["passed"] is True
    assert audit_touch_targets(_good_elements(), standard="material")["passed"] is True


def test_audit_touch_targets_undersized_and_overlap() -> None:
    elems = [
        {"id": "tiny", "x": 10, "y": 10, "w": 24, "h": 24},
        {"id": "ov1", "x": 100, "y": 100, "w": 60, "h": 50},
        {"id": "ov2", "x": 120, "y": 110, "w": 60, "h": 50},
    ]
    res = audit_touch_targets(elems, standard="ios")
    assert res["passed"] is False
    assert res["undersized_count"] == 1
    assert res["overlap_count"] == 1


def test_check_target_spacing_crowded() -> None:
    elems = [
        {"id": "a", "x": 10, "y": 10, "w": 48, "h": 48},
        {"id": "b", "x": 62, "y": 10, "w": 48, "h": 48},  # 4px gap < 8px
    ]
    res = check_target_spacing(elems, min_gap=8.0)
    assert res["passed"] is False
    assert res["crowded_count"] == 1
    assert res["crowded"][0]["gap_px"] == 4.0


def test_score_thumb_zones_primary_hard_detection() -> None:
    elems = [
        {"id": "top_left_cta", "x": 12, "y": 50, "w": 120, "h": 48, "primary": True},
        {"id": "bottom_right_ok", "x": 260, "y": 720, "w": 110, "h": 48, "primary": False},
    ]
    right = score_thumb_zones(elems, viewport_width=390, viewport_height=844, handedness="right")
    assert "top_left_cta" in right["primary_in_hard_zone"]
    assert right["zone_counts"]["natural"] == 1
    assert right["zone_counts"]["hard"] == 1


def test_render_touch_heatmap_svg() -> None:
    out = render_touch_heatmap_svg(_good_elements(), standard="ios", handedness="right")
    assert "<svg" in out["svg"]
    assert "primary_cta" in out["svg"]
    assert "<script" not in out["svg"]


def test_invalid_element_and_standard_raise() -> None:
    with pytest.raises(ValueError, match="positive"):
        audit_touch_targets([{"id": "bad", "x": 0, "y": 0, "w": 0, "h": 40}])
    with pytest.raises(ValueError, match="Unsupported standard"):
        audit_touch_targets(_good_elements(), standard="tv")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("score_thumb_zones", {"elements": _good_elements()})
    assert res["ergonomics_score"] > 50.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
