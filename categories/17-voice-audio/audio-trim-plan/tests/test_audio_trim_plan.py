"""Unit tests for audio-trim-plan plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_edl_timeline,
    build_edit_plan,
    handle_tool_call,
    ripple_shift_chapters,
    ripple_shift_subtitles,
)

SAMPLE_SRT = """1
00:00:01,000 --> 00:00:05,000
Opening line.

2
00:00:12,000 --> 00:00:18,000
Cut retake line.

3
00:00:30,000 --> 00:00:35,000
After the cut.
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-audio-trim-plan"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_edit_plan",
        "ripple_shift_chapters",
        "ripple_shift_subtitles",
        "audit_edl_timeline",
    }


def test_build_edit_plan_from_remove_ranges() -> None:
    plan = build_edit_plan(
        total_duration_sec=60.0,
        remove_ranges=[{"start_sec": 10.0, "end_sec": 20.0}, {"start_sec": 18.0, "end_sec": 25.0}],
        fps=30.0,
        title="EP05",
    )
    assert plan["segment_count"] == 2
    assert plan["removed_duration_sec"] == 15.0
    assert plan["output_duration_sec"] == 45.0
    assert "TITLE: EP05" in plan["edl_text"]
    assert audit_edl_timeline(plan["segments"], total_duration_sec=60.0)["passed"] is True


def test_build_edit_plan_from_keep_ranges() -> None:
    plan = build_edit_plan(
        total_duration_sec=100.0,
        keep_ranges=[{"start_sec": 5.0, "end_sec": 15.0}, {"start_sec": 40.0, "end_sec": 60.0}],
    )
    assert plan["segment_count"] == 2
    assert plan["output_duration_sec"] == 30.0
    assert plan["removed_duration_sec"] == 70.0


def test_ripple_shift_chapters_remaps_and_snaps() -> None:
    plan = build_edit_plan(60.0, remove_ranges=[{"start_sec": 10.0, "end_sec": 25.0}])
    chapters = [
        {"start_sec": 0, "title": "Intro"},
        {"start_sec": 15, "title": "Inside Cut"},
        {"start_sec": 30, "title": "Main Topic"},
    ]
    res = ripple_shift_chapters(chapters, plan["segments"])
    assert res["chapter_count"] == 3
    assert res["snapped_count"] == 1
    assert res["chapters"][1]["dest_start_ms"] == 10000
    assert res["chapters"][1]["snapped_from_cut"] is True
    assert res["chapters"][2]["dest_start_ms"] == 15000
    assert res["chapters"][2]["timestamp"] == "00:15"


def test_ripple_shift_subtitles_drops_cut_and_shifts_rest() -> None:
    plan = build_edit_plan(60.0, remove_ranges=[{"start_sec": 10.0, "end_sec": 25.0}])
    shifted = ripple_shift_subtitles(SAMPLE_SRT, plan["segments"])
    assert shifted["cue_count"] == 2
    assert shifted["dropped_count"] == 1
    assert "Opening line." in shifted["srt"]
    assert "Cut retake line." not in shifted["srt"]
    assert "00:00:15,000 --> 00:00:20,000" in shifted["srt"]


def test_audit_edl_detects_overlap_gap_and_bounds() -> None:
    bad_segments = [
        {"source_start_ms": 0, "source_end_ms": 5000, "dest_start_ms": 0, "dest_end_ms": 5000},
        {"source_start_ms": 6000, "source_end_ms": 12000, "dest_start_ms": 4000, "dest_end_ms": 10000},
        {"source_start_ms": 12000, "source_end_ms": 15000, "dest_start_ms": 11000, "dest_end_ms": 14000},
    ]
    rep = audit_edl_timeline(bad_segments, total_duration_sec=10.0)
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "dest_overlap" in codes
    assert "dest_gap" in codes
    assert "out_of_bounds" in codes


def test_build_edit_plan_rejects_both_keep_and_remove() -> None:
    with pytest.raises(ValueError, match="not both"):
        build_edit_plan(60.0, remove_ranges=[{"start_sec": 0, "end_sec": 5}], keep_ranges=[{"start_sec": 5, "end_sec": 10}])


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("build_edit_plan", {"total_duration_sec": 30.0})
    assert res["segment_count"] == 1
    assert res["output_duration_sec"] == 30.0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="positive"):
        build_edit_plan(0.0)
