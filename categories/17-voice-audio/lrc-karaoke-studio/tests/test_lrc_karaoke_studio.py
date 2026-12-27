"""Unit tests for lrc-karaoke-studio plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_lrc_subtitles,
    handle_tool_call,
    lint_lrc,
    merge_bilingual_lrc,
    parse_lrc,
    rescale_lrc,
)

ENHANCED_LRC = """[ti:Sunrise Loop]
[ar:Demo Artist]
[offset:200]
[00:01.00]<00:01.00>Hel<00:01.35>lo <00:01.80>world
[00:04.00]<00:04.00>Sing <00:04.60>a<00:05.00>long
"""

TRANSLATION_LRC = """[00:01.30]你好世界
[00:04.25]一起歌唱
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-lrc-karaoke-studio"
    assert {t["name"] for t in TOOL_SPEC} == {
        "lint_lrc",
        "rescale_lrc",
        "merge_bilingual_lrc",
        "export_lrc_subtitles",
    }


def test_parse_enhanced_lrc_and_metadata_offset() -> None:
    parsed = parse_lrc(ENHANCED_LRC, apply_offset=True)
    assert parsed["metadata"]["ti"] == "Sunrise Loop"
    assert parsed["is_enhanced"] is True
    assert parsed["lines"][0]["time_ms"] == 1200
    assert parsed["lines"][0]["text"] == "Hello world"
    assert len(parsed["lines"][0]["syllables"]) == 3
    assert parsed["lines"][0]["syllables"][1]["time_ms"] == 1550


def test_lint_valid_enhanced_lrc_passes() -> None:
    report = lint_lrc(ENHANCED_LRC, track_duration_ms=10000, apply_offset=True)
    assert report["passed"] is True
    assert report["error_count"] == 0
    assert report["syllable_count"] == 6


def test_lint_detects_line_and_syllable_errors() -> None:
    broken = """[00:05.00]<00:04.50>Early <00:06.50>Late <00:06.00>Back
[00:03.00]Out of order line
[00:03.00]Duplicate line
"""
    report = lint_lrc(broken, track_duration_ms=4500)
    assert report["passed"] is False
    codes = {i["code"] for i in report["issues"]}
    assert "syllable_before_line" in codes
    assert "syllable_out_of_order" in codes
    assert "line_out_of_order" in codes
    assert "duplicate_line_timestamp" in codes
    assert "line_past_duration" in codes


def test_rescale_lrc_shifts_and_scales_syllables() -> None:
    res = rescale_lrc(ENHANCED_LRC, offset_ms=500, speed=1.5, apply_meta_offset=True)
    assert res["line_count"] == 2
    assert "[offset:" not in res["content"]
    re_parsed = parse_lrc(res["content"])
    # (1000 + 200) * 1.5 + 500 = 2300ms -> 00:02.30
    assert re_parsed["lines"][0]["time_ms"] == 2300
    assert re_parsed["lines"][0]["syllables"][1]["time_ms"] == 2830


def test_merge_bilingual_lrc_inline_and_stacked() -> None:
    merged_stacked = merge_bilingual_lrc(ENHANCED_LRC, TRANSLATION_LRC, tolerance_ms=400, output_mode="stacked")
    assert merged_stacked["matched_pairs"] == 2
    assert "[00:01.20]Hello world\n[00:01.20]你好世界" in merged_stacked["content"]

    merged_inline = merge_bilingual_lrc(ENHANCED_LRC, TRANSLATION_LRC, tolerance_ms=400, output_mode="inline")
    assert "[00:01.20]Hello world / 你好世界" in merged_inline["content"]


def test_export_lrc_to_srt_vtt_and_grouped_bilingual() -> None:
    merged = merge_bilingual_lrc(ENHANCED_LRC, TRANSLATION_LRC, output_mode="stacked")["content"]
    srt_res = export_lrc_subtitles(merged, output_format="srt")
    assert srt_res["cue_count"] == 2
    assert "00:00:01,200 --> 00:00:04,200" in srt_res["content"]
    assert "Hello world\n你好世界" in srt_res["content"]

    vtt_res = export_lrc_subtitles(ENHANCED_LRC, output_format="vtt")
    assert vtt_res["content"].startswith("WEBVTT")
    assert "00:00:01.200 --> 00:00:04.200" in vtt_res["content"]


def test_handle_tool_call_and_error_cases() -> None:
    res = handle_tool_call("export_lrc_subtitles", {"content": ENHANCED_LRC, "output_format": "lrc"})
    assert res["output_format"] == "lrc"
    assert res["cue_count"] == 2

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="positive"):
        rescale_lrc(ENHANCED_LRC, speed=0.0)
    with pytest.raises(ValueError, match="output_mode"):
        merge_bilingual_lrc(ENHANCED_LRC, TRANSLATION_LRC, output_mode="side")
