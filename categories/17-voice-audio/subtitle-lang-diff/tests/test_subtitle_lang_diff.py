"""Unit tests for subtitle-lang-diff."""

from __future__ import annotations

import pytest

from src.subtitle_lang_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_bilingual_subtitles,
    build_bilingual_cue_report,
    compute_length_ratio_stats,
    find_untranslated_cues,
    handle_tool_call,
)

SRC_SRT = """1
00:00:00,000 --> 00:00:03,000
Welcome to our engineering podcast today.

2
00:00:03,200 --> 00:00:06,000
How do you handle audio latency?
"""

TGT_ZH_CLEAN = """1
00:00:00,000 --> 00:00:03,000
欢迎收听我们今天的工程播客。

2
00:00:03,200 --> 00:00:06,000
你们是如何处理音频延迟的？
"""


def test_clean_bilingual_pair_passes():
    res = audit_bilingual_subtitles(SRC_SRT, TGT_ZH_CLEAN, pair_mode="en_to_zh")
    assert res["passed"] is True
    assert res["error_count"] == 0
    assert res["warning_count"] == 0
    assert res["source_cue_count"] == 2
    assert res["target_cue_count"] == 2


def test_detects_cue_count_mismatch():
    short_tgt = """1
00:00:00,000 --> 00:00:03,000
欢迎收听今天的播客。
"""
    res = audit_bilingual_subtitles(SRC_SRT, short_tgt)
    assert res["passed"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "cue_count_mismatch" in codes


def test_detects_timing_drift_and_excess_lines():
    bad_tgt = """1
00:00:00,800 --> 00:00:03,000
欢迎
收听
工程播客。

2
00:00:03,200 --> 00:00:06,000
你们如何处理音频延迟。
"""
    res = audit_bilingual_subtitles(SRC_SRT, bad_tgt, max_time_drift_ms=250, max_lines=2)
    codes = {i["code"] for i in res["issues"]}
    assert "timing_drift" in codes
    assert "target_too_many_lines" in codes
    assert "question_punct_mismatch" in codes


def test_find_untranslated_cues_identical_and_missing_cjk():
    bad_tgt = """1
00:00:00,000 --> 00:00:03,000
Welcome to our engineering podcast today.

2
00:00:03,200 --> 00:00:06,000
How do we handle latency now?
"""
    res = find_untranslated_cues(SRC_SRT, bad_tgt, expect_target_cjk=True)
    assert res["untranslated_count"] == 2
    assert res["items"][0]["reason"] == "identical_to_source"
    assert res["items"][1]["reason"] == "no_cjk_characters"


def test_compute_length_ratio_stats_flags_outliers():
    verbose_tgt = """1
00:00:00,000 --> 00:00:03,000
非常非常非常非常非常非常非常非常非常非常非常非常非常冗长的中文翻译文本内容在这里出现。

2
00:00:03,200 --> 00:00:06,000
好？
"""
    stats = compute_length_ratio_stats(SRC_SRT, verbose_tgt, pair_mode="en_to_zh")
    assert stats["cue_count"] == 2
    assert stats["outlier_count"] == 2
    assert stats["max_ratio"] > stats["expected_range"][1]
    assert stats["min_ratio"] < stats["expected_range"][0]


def test_webvtt_header_supported():
    vtt_src = "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\nGood morning everyone.\n"
    vtt_tgt = "WEBVTT\n\n00:00:00.000 --> 00:00:02.000\n大家早上好。\n"
    res = audit_bilingual_subtitles(vtt_src, vtt_tgt, pair_mode="en_to_zh")
    assert res["passed"] is True
    assert res["paired_count"] == 1


def test_build_bilingual_cue_report_markdown():
    rep = build_bilingual_cue_report(SRC_SRT, TGT_ZH_CLEAN, pair_mode="en_to_zh")
    assert rep["passed"] is True
    assert "# Bilingual Subtitle QA (en_to_zh)" in rep["markdown"]
    assert "No issues detected" in rep["markdown"]


def test_handle_tool_call_and_error_cases():
    assert PLUGIN_ID == "superai-subtitle-lang-diff"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("find_untranslated_cues", {"source_sub": SRC_SRT, "target_sub": TGT_ZH_CLEAN})
    assert out["untranslated_count"] == 0
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported pair_mode"):
        audit_bilingual_subtitles(SRC_SRT, TGT_ZH_CLEAN, pair_mode="fr_to_de")
