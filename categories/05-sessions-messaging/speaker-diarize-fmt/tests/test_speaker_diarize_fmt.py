"""Tests for speaker-diarize-fmt plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import speaker_diarize_fmt as mod

REQUIRED_MANIFEST_KEYS = {
    "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
    "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
    "zero_trust_verified",
}


def test_manifest_contract() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    assert set(manifest.keys()) == REQUIRED_MANIFEST_KEYS
    assert manifest["id"] == mod.PLUGIN_ID == "superai-speaker-diarize-fmt"
    assert manifest["slug"] == "speaker-diarize-fmt"
    assert manifest["category"] == "会话与消息"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["compat"] == ["superai", "mcp", "dsh"]
    assert manifest["zero_trust_verified"] is True


def test_parse_webvtt_voice_tags() -> None:
    vtt = (
        "WEBVTT\n\n"
        "00:00:01.000 --> 00:00:04.000\n"
        "<v Alice>Welcome everyone to the review.</v>\n\n"
        "00:00:04.500 --> 00:00:07.500\n"
        "<v Bob>Thanks Alice, ready to start.</v>\n"
    )
    res = mod.parse_diarized_transcript(vtt)
    assert res["detected_format"] == "vtt"
    assert res["segment_count"] == 2
    assert res["speakers"] == ["Alice", "Bob"]
    assert res["segments"][0]["duration_ms"] == 3000


def test_parse_srt_and_raw_logs() -> None:
    srt = "1\n00:00:00,500 --> 00:00:02,500\nSPEAKER_00: Hello team.\n"
    parsed_srt = mod.parse_diarized_transcript(srt)
    assert parsed_srt["detected_format"] == "srt"
    assert parsed_srt["segments"][0]["speaker"] == "SPEAKER_00"

    raw = "[00:01:10] 张三: 今天先过一下进度。\n[00:01:20] 李四: 接口已完成联调。\n"
    parsed_raw = mod.parse_diarized_transcript(raw)
    assert parsed_raw["detected_format"] == "raw"
    assert parsed_raw["segment_count"] == 2
    assert parsed_raw["segments"][0]["start_ms"] == 70000


def test_merge_speaker_turns_within_gap() -> None:
    segs = [
        {"start_ms": 0, "end_ms": 2000, "speaker": "Alice", "text": "First part."},
        {"start_ms": 2800, "end_ms": 4000, "speaker": "Alice", "text": "Second part."},
        {"start_ms": 7000, "end_ms": 9000, "speaker": "Alice", "text": "After long pause."},
        {"start_ms": 9200, "end_ms": 11000, "speaker": "Bob", "text": "Agreed."},
    ]
    res = mod.merge_speaker_turns(segs, max_gap_ms=1000)
    assert res["turns_collapsed"] == 1
    assert res["merged_count"] == 3
    assert res["segments"][0]["text"] == "First part. Second part."


def test_analyze_talk_time_and_interruptions() -> None:
    segs = [
        {"start_ms": 0, "end_ms": 6000, "speaker": "Alice", "text": "Here is the full rollout plan."},
        {"start_ms": 5500, "end_ms": 8500, "speaker": "Bob", "text": "Wait, quick question."},
    ]
    res = mod.analyze_talk_time(segs, overlap_min_ms=200)
    assert res["total_duration_ms"] == 9000
    assert res["interruption_count"] == 1
    assert res["speakers"][0]["speaker"] == "Alice"
    assert round(res["speakers"][0]["talk_time_pct"]) == 67


def test_rename_speakers() -> None:
    segs = [{"start_ms": 0, "end_ms": 1000, "speaker": "SPEAKER_00", "text": "Hi"}]
    out = mod.rename_speakers(segs, {"SPEAKER_00": "Alice"})
    assert out["renamed_segments"] == 1
    assert out["segments"][0]["speaker"] == "Alice"


def test_export_formatted_transcript_all_formats() -> None:
    segs = [{"start_ms": 1000, "end_ms": 3500, "speaker": "Alice", "text": "Hello world."}]
    md = mod.export_formatted_transcript(segs, fmt="markdown", title="Standup")
    assert "# Standup" in md["rendered"]
    assert "**[00:00:01] Alice**" in md["rendered"]

    srt = mod.export_formatted_transcript(segs, fmt="srt")
    assert "00:00:01,000 --> 00:00:03,500" in srt["rendered"]
    assert "Alice: Hello world." in srt["rendered"]

    js = mod.export_formatted_transcript(segs, fmt="json")
    assert len(json.loads(js["rendered"])["segments"]) == 1


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_diarized_transcript", {"content": "   "})["ok"] is False
    assert mod.handle_tool("merge_speaker_turns", {"segments": []})["ok"] is False
    assert mod.handle_tool("export_formatted_transcript", {"segments": [], "fmt": "ass"})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    rc = mod.main([
        "--tool", "parse_diarized_transcript",
        "--args", json.dumps({"content": "[00:00:05] Alice: Ready."}),
    ])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["segment_count"] == 1
