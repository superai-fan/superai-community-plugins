"""Unit tests for srt-prof-format."""

from __future__ import annotations

import pytest

from src.srt_prof_format import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_caption_formatting,
    balance_caption_text,
    clean_caption_punctuation,
    handle_tool_call,
    reformat_captions,
)

MESSY_SRT = """1
00:00:00,000 --> 00:00:04,000
We are building a comprehensive pure Python broadcast caption formatter for creators everywhere today.

2
00:00:04,200 --> 00:00:07,000
Please send the
notes tomorrow  morning , thanks....
"""


def test_audit_detects_long_line_orphan_and_spacing():
    rep = audit_caption_formatting(MESSY_SRT, max_latin_chars=42, max_cjk_chars=16)
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "line_too_long" in codes
    assert "orphan_word_break" in codes
    assert "double_space" in codes
    assert "space_before_punct" in codes


def test_balance_latin_prefers_bottom_heavy_no_orphan():
    res = balance_caption_text("Welcome to the clean broadcast caption studio", max_latin_chars=42, prefer_bottom_heavy=True)
    assert res["language"] == "latin"
    assert res["line_count"] == 2
    assert res["line_lengths"][0] <= res["line_lengths"][1] + 2
    assert res["lines"][0].split(" ")[-1].lower() not in {"to", "the", "a"}


def test_balance_cjk_breaks_on_punctuation():
    res = balance_caption_text("欢迎收听今天的广播节目，我们来测试双行平衡。", max_cjk_chars=16)
    assert res["language"] == "cjk"
    assert res["line_count"] == 2
    assert res["lines"][0].endswith("，")
    assert all(len(ln) <= 16 for ln in res["lines"])


def test_reformat_captions_fixes_orphan_and_long_lines():
    srt = "1\n00:00:00,000 --> 00:00:04,000\nThis broadcast subtitle line is slightly too long to stay on a single line.\n"
    res = reformat_captions(srt, max_latin_chars=42)
    assert res["reformatted_count"] == 1
    rep = audit_caption_formatting(res["content"], max_latin_chars=42)
    assert rep["error_count"] == 0


def test_clean_caption_punctuation_normalizes():
    res = clean_caption_punctuation(MESSY_SRT)
    assert res["cleaned_count"] == 1
    assert "morning, thanks..." in res["content"]
    assert "  " not in res["content"]


def test_audit_detects_cjk_overflow():
    zh_srt = "1\n00:00:00,000 --> 00:00:03,000\n这是一条明显超过十六个中文字符上限的测试字幕。\n"
    rep = audit_caption_formatting(zh_srt, max_cjk_chars=16)
    assert rep["passed"] is False
    assert any(i["code"] == "line_too_long" for i in rep["issues"])


def test_webvtt_header_preserved():
    vtt = "WEBVTT\n\n00:00:00.000 --> 00:00:03.000\nHello  world !\n"
    res = clean_caption_punctuation(vtt)
    assert res["format"] == "vtt"
    assert res["content"].startswith("WEBVTT\n\n")
    assert "Hello world!" in res["content"]


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-srt-prof-format"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("balance_caption_text", {"text": "Short caption."})
    assert out["line_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="must be a string"):
        audit_caption_formatting(123)  # type: ignore[arg-type]
