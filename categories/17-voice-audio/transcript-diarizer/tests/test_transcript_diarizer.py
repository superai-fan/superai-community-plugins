"""Unit tests for transcript-diarizer plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_speakers,
    clean_transcript,
    extract_action_items,
    format_transcript,
    handle_tool_call,
    parse_transcript,
    process_meeting_transcript,
)

SAMPLE_EN = """
[00:00:00 - 00:00:06] Alice: Um, I I think we should launch super ai next week, you know.
[00:00:07 - 00:00:11] Alice: Basically, the beta looks solid.
[00:00:10 - 00:00:18] Bob: Sorry, urgent update: I will finalize the audio spec by Friday.
[00:00:18 - 00:00:24] Alice: Great, action item: share the changelog before EOW.
""".strip()

SAMPLE_ZH = """
[00:01:00 - 00:01:10] 张三：嗯，那个，我觉得本周需要完成接口压测。
[00:01:11 - 00:01:18] 张三：然后呢，我来整理压测报告，周五前发给团队。
[00:01:17 - 00:01:25] 李四：好的，待办：更新部署文档，明天确认。
""".strip()


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-transcript-diarizer"
    names = {tool["name"] for tool in TOOL_SPEC}
    assert names == {
        "clean_transcript",
        "analyze_speakers",
        "extract_action_items",
        "process_meeting_transcript",
    }


def test_parse_multiple_transcript_formats() -> None:
    mixed = (
        "[00:00:01 - 00:00:04] Alice: First line.\n"
        "Bob (00:00:05 - 00:00:09): Second line.\n"
        "[00:12] Carol: Third line.\n"
        "Dave: Fourth line."
    )
    segs = parse_transcript(mixed, speaker_aliases={"carol": "Carol Lin"})
    assert len(segs) == 4
    assert segs[0]["speaker"] == "Alice"
    assert segs[1]["speaker"] == "Bob"
    assert segs[2]["speaker"] == "Carol Lin"
    assert segs[3]["start"] >= segs[2]["end"]


def test_clean_english_fillers_stutters_glossary_and_merge() -> None:
    res = clean_transcript(
        SAMPLE_EN,
        glossary={"super ai": "SuperAI"},
        max_merge_gap_sec=3.0,
        output_format="markdown",
    )
    assert res["stats"]["fillers_removed"] >= 3
    assert res["stats"]["glossary_replacements"] == 1
    assert res["stats"]["merged_turns"] == 1
    assert "SuperAI" in res["formatted"]
    assert "I I" not in res["formatted"]
    assert res["segments"][0]["speaker"] == "Alice"
    assert "beta looks solid" in res["segments"][0]["text"]


def test_clean_chinese_fillers_and_srt_format() -> None:
    res = clean_transcript(
        SAMPLE_ZH,
        glossary={"接口压测": "API 压测"},
        max_merge_gap_sec=3.0,
        output_format="srt",
    )
    assert res["stats"]["merged_turns"] == 1
    assert "API 压测" in res["formatted"]
    assert "嗯" not in res["formatted"]
    assert "-->" in res["formatted"]


def test_analyze_speakers_talk_ratio_and_interruptions() -> None:
    stats = analyze_speakers(SAMPLE_EN)
    assert stats["speaker_count"] == 2
    assert stats["interruption_count"] >= 1
    assert any(ev["kind"] == "overlap" for ev in stats["interruption_events"])
    ratio_sum = sum(s["talk_ratio_pct"] for s in stats["speakers"])
    assert 99.0 <= ratio_sum <= 101.0
    bob = next(s for s in stats["speakers"] if s["speaker"] == "Bob")
    assert bob["interruptions_initiated"] >= 1


def test_extract_bilingual_action_items() -> None:
    en_actions = extract_action_items(SAMPLE_EN)
    assert en_actions["count"] >= 2
    owners = {item["owner"] for item in en_actions["action_items"]}
    assert "Bob" in owners
    assert any(item["priority"] == "high" for item in en_actions["action_items"])
    assert any(item["deadline_hint"] and "friday" in item["deadline_hint"].lower() for item in en_actions["action_items"])

    zh_actions = extract_action_items(SAMPLE_ZH)
    assert zh_actions["count"] >= 2
    assert any(item["deadline_hint"] in ("周五前", "明天", "本周") for item in zh_actions["action_items"])


def test_process_meeting_transcript_pipeline() -> None:
    out = process_meeting_transcript(SAMPLE_EN, glossary={"super ai": "SuperAI"}, output_format="text")
    assert "cleaned" in out and "speakers" in out and "action_items" in out
    assert out["speakers"]["speaker_count"] == 2
    assert out["action_items"]["count"] >= 2
    assert "[00:00:00 - 00:00:11] Alice:" in out["cleaned"]["formatted"]


def test_handle_tool_call_and_error_cases() -> None:
    res = handle_tool_call("extract_action_items", {"transcript": SAMPLE_ZH})
    assert res["count"] >= 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        parse_transcript("   ")
    with pytest.raises(ValueError, match="output_format"):
        format_transcript([{"start": 0.0, "end": 1.0, "speaker": "A", "text": "Hi"}], output_format="xml")
