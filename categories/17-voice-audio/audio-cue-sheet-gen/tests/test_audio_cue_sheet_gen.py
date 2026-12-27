"""Unit tests for audio-cue-sheet-gen plugin."""

from __future__ import annotations

import json

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_chapter_timeline,
    convert_chapters,
    generate_cue_sheet,
    handle_tool_call,
    parse_and_validate_cue,
)

SAMPLE_CUE = """REM GENRE Podcast
PERFORMER "Signal Team"
TITLE "Audio Craft Ep 12"
FILE "ep12.wav" WAVE
  TRACK 01 AUDIO
    TITLE "Intro"
    INDEX 01 00:00:00
  TRACK 02 AUDIO
    TITLE "DSP Pipeline"
    INDEX 00 01:28:00
    INDEX 01 01:30:00
  TRACK 03 AUDIO
    TITLE "Wrap Up"
    INDEX 01 05:15:37
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-audio-cue-sheet-gen"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_and_validate_cue",
        "convert_chapters",
        "generate_cue_sheet",
        "audit_chapter_timeline",
    }


def test_parse_and_validate_valid_cue() -> None:
    res = parse_and_validate_cue(SAMPLE_CUE, total_duration_sec=480.0)
    assert res["passed"] is True
    assert res["track_count"] == 3
    assert res["disc"]["title"] == "Audio Craft Ep 12"
    assert res["tracks"][1]["index_00_ms"] == 88000
    assert res["tracks"][1]["start_ms"] == 90000
    assert res["tracks"][2]["end_ms"] == 480000


def test_detect_cue_validation_errors() -> None:
    bad_cue = """TITLE "Broken"
  TRACK 01 AUDIO
    TITLE "First"
    INDEX 01 02:00:00
  TRACK 01 AUDIO
    INDEX 01 01:00:80
  TRACK 03 AUDIO
    TITLE "No Index"
"""
    res = parse_and_validate_cue(bad_cue, total_duration_sec=90.0)
    assert res["passed"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "duplicate_track_number" in codes
    assert "invalid_cue_timestamp" in codes
    assert "missing_index_01" in codes
    assert "track_past_duration" in codes


def test_convert_cue_to_ffmetadata_and_back() -> None:
    ff = convert_chapters(SAMPLE_CUE, "cue", "ffmetadata", total_duration_sec=420.0)
    assert ";FFMETADATA1" in ff["content"]
    assert "[CHAPTER]" in ff["content"]
    assert "START=90000" in ff["content"]

    back_ts = convert_chapters(ff["content"], "ffmetadata", "timestamps")
    assert "00:00 Intro" in back_ts["content"]
    assert "01:30 DSP Pipeline" in back_ts["content"]


def test_convert_timestamps_to_podlove_json_and_cue() -> None:
    ts_list = "00:00 Intro\n02:15 Loudness Check\n07:30 Closing\n"
    pod = convert_chapters(ts_list, "timestamps", "podlove_json")
    data = json.loads(pod["content"])
    assert data["version"] == "1.2.0"
    assert len(data["chapters"]) == 3
    assert data["chapters"][1]["start"] == "00:02:15.000"

    cue = convert_chapters(pod["content"], "podlove_json", "cue", title="Show 1", performer="Host")
    assert 'TRACK 02 AUDIO' in cue["content"]
    assert "INDEX 01 02:15:00" in cue["content"]


def test_generate_cue_sheet_with_pregap() -> None:
    out = generate_cue_sheet(
        title="Demo EP",
        performer="Studio",
        tracks=[
            {"title": "Opening", "start_sec": 0},
            {"title": "Main", "start_sec": 65, "pregap_ms": 63000},
        ],
    )
    assert out["track_count"] == 2
    assert "INDEX 00 01:03:00" in out["cue"]
    assert "INDEX 01 01:05:00" in out["cue"]
    assert parse_and_validate_cue(out["cue"])["passed"] is True


def test_audit_chapter_timeline_catches_overlap_and_short() -> None:
    overlapping_ff = """;FFMETADATA1
[CHAPTER]
TIMEBASE=1/1000
START=0
END=2000
title=Tiny
[CHAPTER]
TIMEBASE=1/1000
START=1500
END=30000
title=Overlap
[CHAPTER]
TIMEBASE=1/1000
START=90000
END=95000
title=PastEnd
"""
    rep = audit_chapter_timeline(overlapping_ff, "ffmetadata", total_duration_sec=60.0)
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "chapter_too_short" in codes
    assert "overlap" in codes
    assert "past_duration" in codes


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("convert_chapters", {"content": "00:00 Start\n01:00 End", "source_format": "timestamps", "target_format": "cue"})
    assert res["chapter_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported target_format"):
        convert_chapters("00:00 Start", "timestamps", "xml")
    with pytest.raises(ValueError, match="non-empty"):
        parse_and_validate_cue("   ")
