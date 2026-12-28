"""Unit tests for srt-merge-split plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    merge_subtitle_parts,
    shift_subtitle_timestamps,
    split_subtitles_at_markers,
    split_subtitles_by_duration,
)

SAMPLE_SRT = """1
00:00:01,000 --> 00:00:04,000
First line.

2
00:00:05,000 --> 00:00:09,000
Second line.

3
00:00:12,000 --> 00:00:16,000
Third line.

4
00:00:18,000 --> 00:00:22,000
Fourth line.
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-srt-merge-split"
    assert {t["name"] for t in TOOL_SPEC} == {
        "split_subtitles_by_duration",
        "split_subtitles_at_markers",
        "merge_subtitle_parts",
        "shift_subtitle_timestamps",
    }


def test_split_subtitles_by_duration_rebases() -> None:
    res = split_subtitles_by_duration(SAMPLE_SRT, max_part_sec=10.0, rebase_to_zero=True)
    assert res["part_count"] == 2
    assert res["parts"][0]["cue_count"] == 2
    assert res["parts"][1]["cue_count"] == 2
    assert "00:00:00,000 --> 00:00:04,000" in res["parts"][1]["content"]


def test_split_subtitles_at_markers_vtt() -> None:
    res = split_subtitles_at_markers(SAMPLE_SRT, markers_sec=[10.0, 17.0], rebase_to_zero=True, output_format="vtt")
    assert res["part_count"] == 3
    assert res["parts"][0]["content"].startswith("WEBVTT")
    assert "00:00:02.000 --> 00:00:06.000" in res["parts"][1]["content"]


def test_merge_subtitle_parts_with_explicit_duration() -> None:
    part1 = "1\n00:00:01,000 --> 00:00:03,000\nPart one.\n"
    part2 = "1\n00:00:02,000 --> 00:00:05,000\nPart two.\n"
    merged = merge_subtitle_parts(
        [{"content": part1, "duration_sec": 10.0}, {"content": part2, "duration_sec": 8.0}],
        gap_ms=500,
    )
    assert merged["cue_count"] == 2
    assert merged["applied_offsets_ms"] == [0, 10500]
    assert "00:00:12,500 --> 00:00:15,500" in merged["content"]


def test_merge_subtitle_parts_auto_offsets() -> None:
    p1 = "1\n00:00:00,000 --> 00:00:05,000\nA\n"
    p2 = "1\n00:00:01,000 --> 00:00:03,000\nB\n"
    merged = merge_subtitle_parts([{"content": p1}, {"content": p2}])
    assert merged["applied_offsets_ms"] == [0, 5000]
    assert "00:00:06,000 --> 00:00:08,000" in merged["content"]


def test_shift_subtitle_timestamps_positive_and_negative() -> None:
    fwd = shift_subtitle_timestamps(SAMPLE_SRT, offset_ms=2000)
    assert "00:00:03,000 --> 00:00:06,000" in fwd["content"]

    back = shift_subtitle_timestamps(SAMPLE_SRT, offset_ms=-10000, drop_negative=True)
    assert back["dropped_count"] == 2
    assert back["cue_count"] == 2


def test_round_trip_split_then_merge() -> None:
    split = split_subtitles_at_markers(SAMPLE_SRT, markers_sec=[11.0], rebase_to_zero=True)
    merged = merge_subtitle_parts(
        [{"content": split["parts"][0]["content"], "duration_sec": 11.0}, {"content": split["parts"][1]["content"]}]
    )
    assert merged["cue_count"] == 4
    assert "00:00:12,000 --> 00:00:16,000" in merged["content"]


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("shift_subtitle_timestamps", {"content": SAMPLE_SRT, "offset_ms": 500})
    assert out["cue_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="positive"):
        split_subtitles_by_duration(SAMPLE_SRT, max_part_sec=0.0)
    with pytest.raises(ValueError, match="non-empty"):
        merge_subtitle_parts([])
