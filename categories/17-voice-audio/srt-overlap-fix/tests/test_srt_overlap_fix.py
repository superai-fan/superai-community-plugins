"""Unit tests for srt-overlap-fix."""

from __future__ import annotations

import pytest

from src.srt_overlap_fix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_subtitle_overlaps,
    diff_subtitle_timings,
    fix_subtitle_timings,
    handle_tool_call,
    snap_micro_gaps,
)

OVERLAPPING_SRT = """1
00:00:00,000 --> 00:00:02,500
First line here.

2
00:00:02,000 --> 00:00:04,000
Second overlapping line.

3
00:00:04,080 --> 00:00:04,300
Too short.
"""


def test_audit_detects_overlap_micro_gap_and_short_duration():
    rep = audit_subtitle_overlaps(OVERLAPPING_SRT, micro_gap_ms=120, min_duration_ms=500)
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "cue_overlap" in codes
    assert "micro_gap" in codes
    assert "short_duration" in codes


def test_fix_trim_previous_clears_all_issues():
    fixed = fix_subtitle_timings(OVERLAPPING_SRT, strategy="trim_previous", min_gap_ms=40, snap_gap_threshold_ms=120, min_duration_ms=500)
    assert fixed["change_count"] >= 2
    rep = audit_subtitle_overlaps(fixed["content"], micro_gap_ms=30, min_duration_ms=500)
    assert rep["error_count"] == 0
    assert rep["warning_count"] == 0


def test_fix_midpoint_splits_overlap():
    fixed = fix_subtitle_timings(OVERLAPPING_SRT, strategy="midpoint", min_gap_ms=40)
    rep = audit_subtitle_overlaps(fixed["content"], micro_gap_ms=30, min_duration_ms=500)
    assert rep["error_count"] == 0
    assert "00:00:02,230" in fixed["content"]


def test_fix_push_next_shifts_forward():
    fixed = fix_subtitle_timings(OVERLAPPING_SRT, strategy="push_next", min_gap_ms=50)
    rep = audit_subtitle_overlaps(fixed["content"], micro_gap_ms=30, min_duration_ms=500)
    assert rep["error_count"] == 0
    assert "00:00:02,550" in fixed["content"]


def test_snap_micro_gaps_only_touches_small_gaps():
    srt = """1
00:00:00,000 --> 00:00:01,000
A

2
00:00:01,100 --> 00:00:02,000
B

3
00:00:03,000 --> 00:00:04,000
C
"""
    res = snap_micro_gaps(srt, threshold_ms=150, target_gap_ms=0)
    assert res["snapped_count"] == 1
    assert "00:00:00,000 --> 00:00:01,100" in res["content"]
    assert "00:00:01,100 --> 00:00:02,000" in res["content"]


def test_diff_subtitle_timings_reports_deltas():
    fixed = fix_subtitle_timings(OVERLAPPING_SRT, strategy="trim_previous", min_gap_ms=40)
    diff = diff_subtitle_timings(OVERLAPPING_SRT, fixed["content"])
    assert diff["changed_cue_count"] >= 2
    assert diff["diffs"][0]["end_delta_ms"] < 0


def test_webvtt_header_preserved():
    vtt = """WEBVTT

00:00:00.000 --> 00:00:02.000
One

00:00:01.500 --> 00:00:03.000
Two
"""
    fixed = fix_subtitle_timings(vtt, strategy="trim_previous", min_gap_ms=50)
    assert fixed["format"] == "vtt"
    assert fixed["content"].startswith("WEBVTT\n\n")
    assert audit_subtitle_overlaps(fixed["content"], micro_gap_ms=40)["error_count"] == 0


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-srt-overlap-fix"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_subtitle_overlaps", {"subtitle": OVERLAPPING_SRT})
    assert out["error_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported strategy"):
        fix_subtitle_timings(OVERLAPPING_SRT, strategy="delete_all")
