"""Unit tests for audio-chapter-vtt."""

from __future__ import annotations

import pytest

from src.audio_chapter_vtt import (
    PLUGIN_ID,
    TOOL_SPEC,
    compile_chapters_vtt,
    handle_tool_call,
    lint_chapter_track,
    normalize_chapter_timeline,
    parse_chapters_vtt,
)


def test_compile_chapters_vtt_infers_end_times():
    res = compile_chapters_vtt(
        chapters=[
            {"title": "Intro", "start": "00:00"},
            {"title": "Deep Dive", "start": "01:30"},
            {"title": "Wrap Up", "start": "04:00"},
        ],
        total_duration="05:00",
    )
    assert res["chapter_count"] == 3
    vtt = res["vtt_content"]
    assert vtt.startswith("WEBVTT\n\n")
    assert "00:00:00.000 --> 00:01:30.000" in vtt
    assert "00:04:00.000 --> 00:05:00.000" in vtt


def test_parse_chapters_vtt_roundtrip_and_note_skip():
    vtt = """WEBVTT

NOTE metadata block ignored

ch1
00:00:00.000 --> 00:02:00.000
Opening Theme

ch2
00:02:00.000 --> 00:05:30.500
Guest Interview
"""
    res = parse_chapters_vtt(vtt)
    assert res["chapter_count"] == 2
    assert res["chapters"][0]["id"] == "ch1"
    assert res["chapters"][0]["title"] == "Opening Theme"
    assert res["chapters"][1]["end_ms"] == 330_500


def test_lint_chapter_track_clean_passes():
    compiled = compile_chapters_vtt(
        chapters=[
            {"title": "Intro", "start": 0},
            {"title": "Topic A", "start": 45},
            {"title": "Outro", "start": 180},
        ],
        total_duration=240,
    )
    report = lint_chapter_track(compiled["vtt_content"], total_duration=240)
    assert report["passed"] is True
    assert report["error_count"] == 0
    assert report["warning_count"] == 0


def test_lint_chapter_track_detects_overlap_gap_and_bounds():
    bad_vtt = """WEBVTT

1
00:00:00.000 --> 00:00:30.000
Intro

2
00:00:20.000 --> 00:00:40.000
Overlap

3
00:00:50.000 --> 00:01:20.000
Intro
"""
    report = lint_chapter_track(bad_vtt, total_duration="01:00", max_gap_ms=1000)
    assert report["passed"] is False
    codes = {i["code"] for i in report["issues"]}
    assert "chapter_overlap" in codes
    assert "chapter_gap" in codes
    assert "out_of_bounds" in codes
    assert "duplicate_title" in codes


def test_lint_detects_non_monotonic_and_blank_title():
    bad_vtt = """WEBVTT

00:01:00.000 --> 00:02:00.000
Second First

00:00:10.000 --> 00:00:11.000
"""
    report = lint_chapter_track(bad_vtt)
    codes = {i["code"] for i in report["issues"]}
    assert "non_monotonic_start" in codes
    assert "short_chapter" in codes
    assert "blank_title" in codes


def test_normalize_chapter_timeline_sorts_and_heals():
    res = normalize_chapter_timeline(
        chapters=[
            {"title": "Outro", "start": "03:00", "end": "04:30"},
            {"title": "Intro", "start": "00:00", "end": "01:30"},
            {"title": "Main", "start": "01:00", "end": "02:00"},
        ],
        total_duration="04:00",
    )
    assert res["chapter_count"] == 3
    report = lint_chapter_track(res["vtt_content"], total_duration="04:00")
    assert report["passed"] is True
    assert report["error_count"] == 0
    assert report["warning_count"] == 0


def test_compile_sanitizes_arrow_in_title():
    res = compile_chapters_vtt([{"title": "Part A --> Part B", "start": 0}], total_duration=60)
    assert res["chapters"][0]["title"] == "Part A -> Part B"
    assert res["vtt_content"].count("-->") == 1


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-audio-chapter-vtt"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("compile_chapters_vtt", {"chapters": [{"title": "A", "start": 0}]})
    assert out["chapter_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="WEBVTT header"):
        parse_chapters_vtt("00:00:00.000 --> 00:00:10.000\nHi")
    with pytest.raises(ValueError, match="non-empty"):
        compile_chapters_vtt([])
