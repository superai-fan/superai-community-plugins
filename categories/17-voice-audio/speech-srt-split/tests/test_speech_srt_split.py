"""Unit tests for speech-srt-split plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    optimize_cue_breaks,
    validate_word_timestamps,
    words_to_srt,
    words_to_vtt,
)

SAMPLE_WORDS = [
    {"word": "Welcome", "start": 0.0, "end": 0.4, "speaker": "Host"},
    {"word": "to", "start": 0.42, "end": 0.55, "speaker": "Host"},
    {"word": "our", "start": 0.56, "end": 0.72, "speaker": "Host"},
    {"word": "audio", "start": 0.74, "end": 1.05, "speaker": "Host"},
    {"word": "lab.", "start": 1.06, "end": 1.4, "speaker": "Host"},
    {"word": "Today", "start": 2.4, "end": 2.8, "speaker": "Guest"},
    {"word": "we", "start": 2.82, "end": 2.95, "speaker": "Guest"},
    {"word": "compile", "start": 2.98, "end": 3.4, "speaker": "Guest"},
    {"word": "subtitles.", "start": 3.42, "end": 4.0, "speaker": "Guest"},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-speech-srt-split"
    assert {t["name"] for t in TOOL_SPEC} == {
        "words_to_srt",
        "words_to_vtt",
        "validate_word_timestamps",
        "optimize_cue_breaks",
    }


def test_words_to_srt_splits_on_sentence_and_speaker() -> None:
    res = words_to_srt(SAMPLE_WORDS, include_speaker=True)
    assert res["cue_count"] == 2
    assert "00:00:00,000 --> 00:00:01,400" in res["content"]
    assert "Host: Welcome to our audio lab." in res["content"]
    assert "Guest: Today we compile subtitles." in res["content"]


def test_words_to_vtt_header_and_timestamps() -> None:
    res = words_to_vtt(SAMPLE_WORDS)
    assert res["content"].startswith("WEBVTT")
    assert "00:00:02.400 --> 00:00:04.000" in res["content"]


def test_optimize_cue_breaks_balances_long_sentence() -> None:
    long_words = [
        {"word": w, "start": i * 0.3, "end": (i + 1) * 0.3}
        for i, w in enumerate("We build clean offline pure Python subtitle layout tools for creators".split())
    ]
    res = optimize_cue_breaks(long_words, max_chars_per_line=36, max_lines=2)
    assert res["cue_count"] == 1
    lines = res["cues"][0]["text"].splitlines()
    assert len(lines) == 2


def test_splits_on_pause_gap() -> None:
    words = [
        {"word": "First", "start_ms": 0, "end_ms": 400},
        {"word": "thought", "start_ms": 420, "end_ms": 800},
        {"word": "second", "start_ms": 2000, "end_ms": 2400},
        {"word": "thought", "start_ms": 2420, "end_ms": 2800},
    ]
    res = optimize_cue_breaks(words, pause_break_sec=0.65)
    assert res["cue_count"] == 2


def test_chinese_word_joining_no_extra_spaces() -> None:
    zh = [
        {"word": "你好", "start": 0.0, "end": 0.4},
        {"word": "世界", "start": 0.4, "end": 0.9},
        {"word": "。", "start": 0.9, "end": 1.0},
    ]
    res = words_to_srt(zh)
    assert "你好世界。" in res["content"]


def test_validate_word_timestamps_catches_errors() -> None:
    bad = [
        {"word": "ok", "start": -1.0, "end": 0.5},
        {"word": "flip", "start": 2.0, "end": 1.0},
        {"word": "", "start": 0.8, "end": 1.3},
        {"word": "late", "start": 8.0, "end": 8.4},
    ]
    rep = validate_word_timestamps(bad)
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "negative_time" in codes
    assert "inverted_time" in codes
    assert "blank_word" in codes
    assert "word_overlap" in codes
    assert "long_gap" in codes


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("words_to_srt", {"words": SAMPLE_WORDS})
    assert out["format"] == "srt"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        optimize_cue_breaks([])
    with pytest.raises(ValueError, match="non-empty"):
        validate_word_timestamps([])
