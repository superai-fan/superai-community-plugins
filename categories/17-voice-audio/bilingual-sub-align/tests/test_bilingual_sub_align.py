"""Unit tests for bilingual-sub-align plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    align_subtitles,
    audit_subtitles,
    handle_tool_call,
    merge_bilingual_subtitles,
    parse_subtitles,
    rescale_subtitles,
)

EN_SRT = """1
00:00:01,000 --> 00:00:03,200
Welcome to the launch demo.

2
00:00:03,400 --> 00:00:06,200
Today we show real-time audio sync.

3
00:00:06,500 --> 00:00:09,000
Let's begin!
"""

ZH_SRT = """1
00:00:01,050 --> 00:00:03,150
欢迎来到发布演示。

2
00:00:03,450 --> 00:00:04,800
今天我们展示

3
00:00:04,820 --> 00:00:06,180
实时音频同步。

4
00:00:06,550 --> 00:00:08,950
让我们开始吧！
"""

SAMPLE_VTT = """WEBVTT

00:00:01.000 --> 00:00:03.000 align:center
<i>Hello</i> world

00:00:03.020 --> 00:00:03.300
Fast line
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-bilingual-sub-align"
    names = {t["name"] for t in TOOL_SPEC}
    assert names == {
        "align_subtitles",
        "rescale_subtitles",
        "merge_bilingual_subtitles",
        "audit_subtitles",
    }


def test_parse_srt_and_vtt_strips_tags() -> None:
    en_cues = parse_subtitles(EN_SRT)
    assert len(en_cues) == 3
    assert en_cues[0]["start_ms"] == 1000
    assert en_cues[0]["end_ms"] == 3200

    vtt_cues = parse_subtitles(SAMPLE_VTT)
    assert len(vtt_cues) == 2
    assert vtt_cues[0]["text"] == "Hello world"


def test_dp_alignment_handles_1_to_2_merge() -> None:
    result = align_subtitles(EN_SRT, ZH_SRT)
    assert result["primary_count"] == 3
    assert result["secondary_count"] == 4
    assert result["op_counts"]["1-2"] == 1
    assert len(result["aligned_cues"]) == 3
    merged_row = next(row for row in result["aligned_cues"] if row["op"] == "1-2")
    assert "今天我们展示" in merged_row["secondary_text"]
    assert "实时音频同步" in merged_row["secondary_text"]


def test_rescale_explicit_linear_parameters() -> None:
    res = rescale_subtitles(EN_SRT, scale=1.01, offset_ms=500.0, output_format="vtt")
    assert res["output_format"] == "vtt"
    assert res["content"].startswith("WEBVTT")
    cues = parse_subtitles(res["content"])
    assert cues[0]["start_ms"] == 1510
    assert cues[0]["end_ms"] == 3732


def test_rescale_auto_fits_anchors() -> None:
    anchors = [
        {"source_ms": 1000, "target_ms": 1200},
        {"source_ms": 6500, "target_ms": 7250},
    ]
    res = rescale_subtitles(EN_SRT, anchors=anchors, output_format="srt")
    assert abs(res["scale_a"] - 1.1) < 1e-4
    assert abs(res["offset_b_ms"] - 100.0) < 0.5
    cues = parse_subtitles(res["content"])
    assert cues[0]["start_ms"] == 1200


def test_merge_bilingual_srt_and_ass() -> None:
    merged_srt = merge_bilingual_subtitles(EN_SRT, ZH_SRT, output_format="srt", primary_on_top=False)
    assert merged_srt["cue_count"] == 3
    cues = parse_subtitles(merged_srt["content"])
    assert cues[0]["text"].startswith("欢迎来到发布演示。")
    assert "Welcome to the launch demo." in cues[0]["text"]

    merged_ass = merge_bilingual_subtitles(EN_SRT, ZH_SRT, output_format="ass", title="Demo")
    assert "[Script Info]" in merged_ass["content"]
    assert "Dialogue: 0," in merged_ass["content"]
    assert "\\N" in merged_ass["content"]


def test_audit_subtitles_detects_overlap_gap_and_cps() -> None:
    bad_srt = """1
00:00:01,000 --> 00:00:03,000
Line one
Line two
Line three

2
00:00:02,800 --> 00:00:03,100
This sentence is way too fast to read comfortably!
"""
    report = audit_subtitles(bad_srt)
    assert report["passed"] is False
    assert report["error_count"] >= 1
    assert report["summary_by_code"]["overlap"] == 1
    assert report["summary_by_code"]["too_many_lines"] == 1
    assert report["summary_by_code"]["too_short"] == 1
    assert report["summary_by_code"]["high_cps"] == 1


def test_handle_tool_call_and_error_cases() -> None:
    clean_audit = handle_tool_call("audit_subtitles", {"content": EN_SRT})
    assert clean_audit["passed"] is True
    assert clean_audit["error_count"] == 0

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="positive"):
        rescale_subtitles(EN_SRT, scale=-1.0)
    with pytest.raises(ValueError, match="At least 2"):
        rescale_subtitles(EN_SRT, anchors=[{"source_ms": 0, "target_ms": 100}])
