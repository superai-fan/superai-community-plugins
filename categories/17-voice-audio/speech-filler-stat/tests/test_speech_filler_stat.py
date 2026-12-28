"""Unit tests for speech-filler-stat plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_disfluencies,
    analyze_pace_variance,
    compare_rehearsals,
    handle_tool_call,
    score_speech_clarity,
)

MESSY_EN = "Um, I think I think basically, you know, we should like ship uh ship the audio update today."
CLEAN_EN = "We are ready to ship the audio update today. Every test passed cleanly."
MESSY_ZH = "嗯，那个，我觉得这个 这个方案就是说然后呢需要再优化一下。"


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-speech-filler-stat"
    assert {t["name"] for t in TOOL_SPEC} == {
        "analyze_disfluencies",
        "analyze_pace_variance",
        "score_speech_clarity",
        "compare_rehearsals",
    }


def test_analyze_disfluencies_english_fillers_and_stutters() -> None:
    res = analyze_disfluencies(MESSY_EN, duration_sec=10.0)
    assert res["total_fillers"] >= 5
    assert res["stutter_count"] >= 2
    assert res["fillers_per_min"] is not None and res["fillers_per_min"] >= 30.0
    assert "i think" in res["repeated_bigrams"]


def test_analyze_disfluencies_chinese_fillers() -> None:
    res = analyze_disfluencies(MESSY_ZH)
    assert res["total_fillers"] >= 5
    assert res["stutter_count"] >= 1
    assert res["cjk_char_count"] > 15


def test_analyze_pace_variance_flags_rush_and_slow() -> None:
    segments = [
        {"start_sec": 0.0, "end_sec": 3.0, "text": "One two three four five six seven eight nine ten eleven twelve."},
        {"start_sec": 3.0, "end_sec": 9.0, "text": "Very slow pause here."},
        {"start_sec": 9.0, "end_sec": 15.0, "text": "Normal steady pacing with clear enunciation throughout this section."},
    ]
    res = analyze_pace_variance(segments, rush_wpm=190.0, slow_wpm=80.0)
    assert res["segment_count"] == 3
    assert len(res["rush_segments"]) == 1
    assert len(res["slow_segments"]) == 1
    assert res["pacing_status"] == "uneven_bursts"


def test_score_speech_clarity_grades_and_tips() -> None:
    messy_score = score_speech_clarity(MESSY_EN)
    clean_score = score_speech_clarity(CLEAN_EN)
    assert clean_score["clarity_score"] > messy_score["clarity_score"] + 30.0
    assert clean_score["grade"] == "A"
    assert messy_score["grade"] in ("C", "D")
    assert any("Reduce filler" in tip for tip in messy_score["coaching_tips"])


def test_score_speech_clarity_flags_long_sentences() -> None:
    run_on = " ".join(["clarity"] * 38) + "."
    res = score_speech_clarity(run_on, max_sentence_words=28)
    assert res["long_sentence_count"] == 1
    assert any("Split 1 long sentence" in tip for tip in res["coaching_tips"])


def test_compare_rehearsals_shows_improvement() -> None:
    cmp_res = compare_rehearsals(MESSY_EN, CLEAN_EN)
    assert cmp_res["improved"] is True
    assert cmp_res["score_delta"] > 20.0
    assert cmp_res["filler_pct_delta"] < 0.0
    assert cmp_res["stutter_delta"] < 0


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("score_speech_clarity", {"transcript": CLEAN_EN})
    assert out["grade"] == "A"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        analyze_disfluencies("   ")
    with pytest.raises(ValueError, match="non-empty"):
        analyze_pace_variance([])
