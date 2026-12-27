"""Tests for podcast-chapter-cut plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import podcast_chapter_cut as mod

SAMPLE_TRANSCRIPT = """
[00:00] Host: Welcome to Audio Craft! Today we explore microphones, studio acoustics, and vocal warmth.
[00:35] Guest: Room treatment absorbs harsh reflections so condenser microphones sound clean.
[01:20] Host: Next up, let's talk about podcast monetization, listener sponsors, and newsletter growth.
[02:05] Guest: Our data shows 42% of loyal listeners click sponsor links when the host reads them naturally!
[02:50] Host: Switching gears to editing workflows, loudness standards, and mastering automation.
[03:40] Guest: The biggest mistake beginners make is skipping high-pass filtering and over-compressing speech.
[04:30] Host: Wrapping up, what is the single best lesson you learned this year?
"""


def test_manifest_valid() -> None:
    data = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert data["id"] == "superai-podcast-chapter-cut"
    assert data["category"] == "语音与音频"
    assert data["execution_mode"] == "cloud_mcp"


def test_segment_chapters_detects_topic_shifts() -> None:
    res = mod.handle_tool(
        "segment_chapters",
        {"transcript": SAMPLE_TRANSCRIPT, "min_chapter_seconds": 45, "max_chapters": 5},
    )
    assert res["ok"] is True
    out = res["result"]
    assert out["chapter_count"] >= 3
    assert out["chapters"][0]["timestamp"] == "00:00"
    starts = [c["start_s"] for c in out["chapters"]]
    assert starts == sorted(starts)


def test_generate_show_notes_youtube_block() -> None:
    res = mod.handle_tool(
        "generate_show_notes",
        {
            "title": "Episode 12: Studio & Growth",
            "transcript": SAMPLE_TRANSCRIPT,
            "summary": "A practical chat on recording and monetization.",
            "min_chapter_seconds": 45,
        },
    )
    assert res["ok"] is True
    out = res["result"]
    assert out["youtube_compliant"] is True
    assert "## Chapters" in out["markdown"]
    assert "## Key Takeaways" in out["markdown"]
    assert out["youtube_chapters"].startswith("00:00 ")


def test_pick_clip_highlights_scores_hooks_and_stats() -> None:
    res = mod.handle_tool(
        "pick_clip_highlights",
        {"transcript": SAMPLE_TRANSCRIPT, "target_duration_s": 45, "max_clips": 2},
    )
    assert res["ok"] is True
    clips = res["result"]["clips"]
    assert len(clips) == 2
    assert clips[0]["score"] >= clips[1]["score"]
    assert any("stats:" in r or "hook:" in r for c in clips for r in c["reasons"])


def test_chinese_and_structured_transcript() -> None:
    zh_items = [
        {"start_s": 0, "text": "大家好，今天聊聊语音合成和声音克隆技术。"},
        {"start_s": 45, "text": "语音合成模型可以生成自然的播客旁白。"},
        {"start_s": 110, "text": "接下来我们换个话题，聊一聊音频剪辑与降噪算法。"},
        {"start_s": 165, "text": "降噪算法能够显著提升录音清晰度和听感体验。"},
    ]
    res = mod.segment_chapters(zh_items, min_chapter_seconds=45)
    assert res["chapter_count"] >= 2
    assert res["entry_count"] == 4


def test_empty_and_error_cases() -> None:
    empty = mod.segment_chapters("")
    assert empty["chapter_count"] == 0
    assert mod.pick_clip_highlights("")["clip_count"] == 0
    assert mod.handle_tool("segment_chapters", {"transcript": SAMPLE_TRANSCRIPT, "max_chapters": 0})["ok"] is False
    assert mod.handle_tool("missing_tool", {})["ok"] is False


def test_cli_main(capsys) -> None:
    assert mod.main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)["tools"]) == 3

    rc = mod.main([
        "--tool",
        "generate_show_notes",
        "--args",
        json.dumps({"title": "Demo", "transcript": "[00:00] Intro audio\n[01:30] Next up mixing"}),
    ])
    assert rc == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True
