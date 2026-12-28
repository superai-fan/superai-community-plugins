"""Unit tests for subtitle-read-qa plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_subtitle_readability,
    handle_tool_call,
    rebalance_subtitle_lines,
    snap_to_shot_boundaries,
    summarize_reading_profile,
)

WIDE_SRT = """1
00:00:01,000 --> 00:00:04,000
Welcome to the comprehensive demonstration of our offline pure Python audio pipeline.

2
00:00:04,500 --> 00:00:05,200
This line flashes super fast for viewers!

3
00:00:06,000 --> 00:00:09,000
Hi
there this second line is way longer than the first
"""

ZH_SRT = """1
00:00:01,000 --> 00:00:05,000
今天我们一起体验离线音频质检，看看断行和阅读速度怎么样。
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-subtitle-read-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_subtitle_readability",
        "rebalance_subtitle_lines",
        "snap_to_shot_boundaries",
        "summarize_reading_profile",
    }


def test_audit_detects_cps_wpm_width_and_balance() -> None:
    report = audit_subtitle_readability(WIDE_SRT, max_cps=20.0, max_line_width=42.0)
    codes = {i["code"] for i in report["issues"]}
    assert "high_cps" in codes
    assert "high_wpm" in codes
    assert "line_too_wide" in codes
    assert "unbalanced_lines" in codes


def test_audit_detects_shot_cut_violation() -> None:
    srt = """1
00:00:01,000 --> 00:00:03,100
Crossing the shot cut right near end.
"""
    rep = audit_subtitle_readability(srt, shot_cuts_ms=[3000], shot_clearance_ms=80)
    assert any(i["code"] == "shot_cut_violation" for i in rep["issues"])


def test_rebalance_english_avoids_dangling_words() -> None:
    srt = """1
00:00:00,000 --> 00:00:04,000
We are going to explore the best subtitle breaker in Python
"""
    res = rebalance_subtitle_lines(srt, max_line_width=36.0)
    assert res["rebalanced_count"] == 1
    body_lines = res["content"].strip().splitlines()[2:]
    assert len(body_lines) == 2
    assert not body_lines[0].endswith((" the", " to", " in", " of"))


def test_rebalance_chinese_breaks_on_punctuation() -> None:
    res = rebalance_subtitle_lines(ZH_SRT, max_line_width=54.0, output_format="vtt")
    assert res["output_format"] == "vtt"
    assert res["content"].startswith("WEBVTT")
    lines = res["content"].strip().splitlines()[-2:]
    assert len(lines) == 2
    assert lines[0].endswith("，")


def test_snap_to_shot_boundaries_adjusts_edges() -> None:
    srt = """1
00:00:01,100 --> 00:00:04,900
Aligned near two cuts.
"""
    snapped = snap_to_shot_boundaries(srt, shot_cuts_ms=[1000, 5000], snap_window_ms=250, clearance_ms=80)
    assert snapped["adjustments"] == 2
    assert "00:00:01,080 --> 00:00:04,920" in snapped["content"]


def test_summarize_reading_profile_grades() -> None:
    easy = """1
00:00:01,000 --> 00:00:04,000
Hello world.

2
00:00:04,500 --> 00:00:08,000
Welcome to the show.
"""
    assert summarize_reading_profile(easy)["grade"] == "A"
    assert summarize_reading_profile(WIDE_SRT)["grade"] == "D"


def test_handle_tool_call_and_errors() -> None:
    res = handle_tool_call("summarize_reading_profile", {"content": WIDE_SRT})
    assert res["cue_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        audit_subtitle_readability("   ")
    with pytest.raises(ValueError, match="output_format"):
        rebalance_subtitle_lines(WIDE_SRT, output_format="ass")
