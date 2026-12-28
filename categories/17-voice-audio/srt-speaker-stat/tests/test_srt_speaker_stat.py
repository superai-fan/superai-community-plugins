"""Unit tests for srt-speaker-stat."""

from __future__ import annotations

import pytest

from src.srt_speaker_stat import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_speaker_talk_time,
    build_turn_matrix,
    find_longest_monologues,
    handle_tool_call,
    render_speaker_report_md,
)

DIALOGUE_SRT = """1
00:00:00,000 --> 00:00:10,000
[Host] Welcome everyone to the engineering audio show today.

2
00:00:10,100 --> 00:00:18,100
[Guest] Thanks for inviting me on the podcast.

3
00:00:18,200 --> 00:00:26,200
[Guest] We just shipped a fast offline filter bank.

4
00:00:26,000 --> 00:00:30,000
HOST: That sounds really useful for creators!
"""


def test_analyze_speaker_talk_time_balanced():
    res = analyze_speaker_talk_time(DIALOGUE_SRT)
    assert res["speaker_count"] == 2
    assert res["turn_count"] == 4
    by_sp = {s["speaker"].lower(): s for s in res["speakers"]}
    assert "host" in by_sp and "guest" in by_sp
    assert abs(by_sp["guest"]["talk_sec"] - 16.0) < 0.01
    assert res["gini_imbalance"] <= 0.35


def test_build_turn_matrix_detects_overlap_and_rapid_switches():
    mat = build_turn_matrix(DIALOGUE_SRT, rapid_switch_ms=250)
    assert mat["total_handoffs"] == 2
    assert mat["overlap_handoff_count"] == 1
    assert mat["rapid_switch_count"] == 2


def test_find_longest_monologues_merges_consecutive_turns():
    res = find_longest_monologues(DIALOGUE_SRT, top_n=2, max_gap_ms=500)
    assert res["monologues"][0]["speaker"] == "Guest"
    assert res["monologues"][0]["cue_count"] == 2
    assert abs(res["monologues"][0]["duration_sec"] - 16.1) < 0.05


def test_multi_speaker_single_cue_splits_duration():
    srt = "1\n00:00:00,000 --> 00:00:06,000\n- [Alice] Hello there.\n- [Bob] Hi Alice.\n"
    res = analyze_speaker_talk_time(srt)
    assert res["speaker_count"] == 2
    assert res["speakers"][0]["talk_sec"] == 3.0
    assert res["speakers"][1]["talk_sec"] == 3.0
    assert res["gini_imbalance"] == 0.0
    assert res["balance_label"] == "balanced"


def test_render_speaker_report_md():
    rep = render_speaker_report_md(DIALOGUE_SRT)
    assert rep["speaker_count"] == 2
    assert "# Speaker Talk-Time Analytics" in rep["markdown"]
    assert "| Guest |" in rep["markdown"]


def test_empty_subtitle_returns_clean_defaults():
    res = analyze_speaker_talk_time("")
    assert res["speaker_count"] == 0
    assert res["balance_label"] == "empty"


def test_webvtt_header_supported():
    vtt = "WEBVTT\n\n00:00:00.000 --> 00:00:05.000\n[Host] Solo intro episode.\n"
    res = analyze_speaker_talk_time(vtt)
    assert res["speaker_count"] == 1
    assert res["balance_label"] == "solo"


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-srt-speaker-stat"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("build_turn_matrix", {"subtitle": DIALOGUE_SRT})
    assert out["total_handoffs"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="must be a string"):
        analyze_speaker_talk_time(None)  # type: ignore[arg-type]
