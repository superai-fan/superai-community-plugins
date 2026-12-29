"""Unit tests for story-beat-sheet plugin."""

from __future__ import annotations

import pytest

from src.story_beat_sheet import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_tension_arc,
    audit_story_pacing,
    export_beat_sheet_html,
    get_beat_template,
    handle_tool_call,
)


def _well_paced_scenes() -> list[dict]:
    return [
        {"title": "Opening", "beat": "hook", "position_pct": 0.05, "tension": 3},
        {"title": "Call", "beat": "inciting", "position_pct": 0.12, "tension": 5},
        {"title": "Doorway", "beat": "plot_point_1", "position_pct": 0.25, "tension": 6},
        {"title": "Reveal", "beat": "midpoint", "position_pct": 0.50, "tension": 7},
        {"title": "Dark Hour", "beat": "plot_point_2", "position_pct": 0.75, "tension": 8},
        {"title": "Showdown", "beat": "climax", "position_pct": 0.90, "tension": 10},
    ]


def test_get_beat_templates_counts() -> None:
    stc = get_beat_template("save_the_cat", total_pages=110)
    assert stc["beat_count"] == 15
    assert stc["beats"][-1]["target_page"] == 109

    hj = get_beat_template("hero_journey", total_pages=200)
    assert hj["beat_count"] == 12


def test_audit_well_paced_three_act() -> None:
    res = audit_story_pacing(_well_paced_scenes(), template="three_act")
    assert res["beat_coverage"] == 1.0
    assert res["missing_beats"] == []
    assert res["drift_issues"] == []
    assert res["well_paced"] is True


def test_audit_detects_missing_beats_and_drift() -> None:
    scenes = [
        {"title": "Intro", "beat": "hook", "position_pct": 0.05, "tension": 4},
        {"title": "Late Inciting", "beat": "inciting", "position_pct": 0.40, "tension": 5},
        {"title": "End", "beat": "climax", "position_pct": 0.95, "tension": 8},
    ]
    res = audit_story_pacing(scenes, template="three_act")
    assert "midpoint" in res["missing_beats"]
    assert any(d["beat"] == "inciting" for d in res["drift_issues"])
    assert res["well_paced"] is False


def test_tension_arc_detects_early_peak_and_sagging_middle() -> None:
    scenes = [
        {"title": "S1", "tension": 8},
        {"title": "S2", "tension": 9},
        {"title": "S3", "tension": 2},
        {"title": "S4", "tension": 2},
        {"title": "S5", "tension": 2},
        {"title": "S6", "tension": 4},
    ]
    arc = analyze_tension_arc(scenes)
    assert len(arc["sparkline"]) == 6
    assert any("early" in w.lower() for w in arc["warnings"])
    assert any("sagging middle" in w.lower() for w in arc["warnings"])


def test_tension_arc_flags_flat_and_low_peak() -> None:
    flat = [{"title": f"S{i}", "tension": 5} for i in range(5)]
    arc = analyze_tension_arc(flat)
    assert any("below 7/10" in w for w in arc["warnings"])
    assert any("flat" in w.lower() for w in arc["warnings"])


def test_export_beat_sheet_html_zero_cdn_and_escaped() -> None:
    scenes = _well_paced_scenes()
    scenes[0]["title"] = "Opening <Night & Rain>"
    out = export_beat_sheet_html(scenes, title="Pilot <Draft>", template="three_act")
    assert out["zero_cdn"] is True
    assert "Pilot &lt;Draft&gt;" in out["html"]
    assert "Opening &lt;Night &amp; Rain&gt;" in out["html"]
    assert "<polyline " in out["html"]
    assert "cdn." not in out["html"]


def test_handle_tool_call_dispatch() -> None:
    assert PLUGIN_ID == "superai-story-beat-sheet"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("get_beat_template", {"template": "three_act"})
    assert out["beat_count"] == 6


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="Unsupported template"):
        get_beat_template("dan_harmon")
    with pytest.raises(ValueError, match="cannot be empty"):
        analyze_tension_arc([])
    with pytest.raises(ValueError, match="total_pages"):
        get_beat_template("three_act", total_pages=3)
