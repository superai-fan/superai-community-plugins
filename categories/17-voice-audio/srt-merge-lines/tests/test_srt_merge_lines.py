"""Unit tests for srt-merge-lines."""

from __future__ import annotations

import pytest

from src.srt_merge_lines import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_consolidation_stats,
    detect_fragmented_cues,
    handle_tool_call,
    merge_short_cues,
    smooth_cue_pauses,
)

FRAG_EN = """1
00:00:00,000 --> 00:00:00,900
We are building

2
00:00:01,000 --> 00:00:02,100
clean offline audio tools.

3
00:00:02,300 --> 00:00:03,100
[Host] Welcome

4
00:00:03,200 --> 00:00:04,200
[Guest] Thank you.
"""


def test_merge_short_cues_merges_same_sentence_not_speaker_change():
    res = merge_short_cues(FRAG_EN, max_gap_ms=450, max_duration_ms=5500, max_chars=72, max_cps=25.0)
    assert res["original_count"] == 4
    assert res["merged_count"] == 3
    assert "We are building clean offline audio tools." in res["content"]
    assert "[Host] Welcome" in res["content"]
    assert "[Guest] Thank you." in res["content"]


def test_merge_same_speaker_dedupes_prefix():
    srt = """1
00:00:00,000 --> 00:00:01,000
[Host] Let us check

2
00:00:01,100 --> 00:00:02,300
[Host] the timing now.
"""
    res = merge_short_cues(srt, max_cps=25.0)
    assert res["merged_count"] == 1
    assert "[Host] Let us check the timing now." in res["content"]


def test_merge_chinese_without_extra_space():
    zh = """1
00:00:00,000 --> 00:00:01,000
今天我们一起

2
00:00:01,100 --> 00:00:02,200
测试字幕合并。
"""
    res = merge_short_cues(zh, max_cps=20.0)
    assert res["merged_count"] == 1
    assert "今天我们一起测试字幕合并。" in res["content"]


def test_respects_max_gap_and_max_duration():
    wide_gap = """1
00:00:00,000 --> 00:00:01,000
First part

2
00:00:03,000 --> 00:00:04,000
second part.
"""
    res = merge_short_cues(wide_gap, max_gap_ms=500)
    assert res["merged_count"] == 2


def test_detect_fragmented_cues_flags_rapid_splits():
    rep = detect_fragmented_cues(FRAG_EN, short_cue_ms=1200, short_chars=16)
    assert rep["cue_count"] == 4
    assert rep["fragmented_count"] >= 2


def test_compare_consolidation_stats():
    cmp_res = compare_consolidation_stats(FRAG_EN, max_cps=25.0)
    assert cmp_res["before"]["cue_count"] == 4
    assert cmp_res["after"]["cue_count"] == 3
    assert cmp_res["after"]["mean_duration_ms"] > cmp_res["before"]["mean_duration_ms"]


def test_smooth_cue_pauses_preserves_cue_count():
    res = smooth_cue_pauses(FRAG_EN, max_gap_ms=250, keep_gap_ms=40)
    assert res["cue_count"] == 4
    assert res["smoothed_count"] >= 2
    assert "00:00:00,000 --> 00:00:00,960" in res["content"]


def test_handle_tool_call_and_webvtt():
    assert PLUGIN_ID == "superai-srt-merge-lines"
    assert len(TOOL_SPEC) == 4
    vtt = "WEBVTT\n\n00:00:00.000 --> 00:00:01.000\nHello\n\n00:00:01.100 --> 00:00:02.200\nworld.\n"
    out = handle_tool_call("merge_short_cues", {"subtitle": vtt, "max_cps": 20.0})
    assert out["format"] == "vtt"
    assert out["merged_count"] == 1
    assert out["content"].startswith("WEBVTT\n\n")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
