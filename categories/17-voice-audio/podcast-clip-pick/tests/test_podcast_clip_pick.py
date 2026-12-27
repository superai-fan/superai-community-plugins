"""Unit tests for podcast-clip-pick plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_clip_edl,
    generate_clip_captions,
    handle_tool_call,
    pick_highlight_clips,
    score_clip_window,
)

SAMPLE_TRANSCRIPT = """[00:00 - 00:18] Host: Why do 80% of solo podcasts lose listeners in the first minute?
[00:18 - 00:42] Guest: Because the secret is consistent loudness, which saves ears and improves retention by 30%!
[00:45 - 01:10] Host: Okay let's switch to microphones and desk stands for a moment.
[01:10 - 01:40] Guest: Most people make the mistake of ignoring room echo, yet acoustic panels doubled our clarity.
[01:42 - 02:10] Host: Thank you for joining today, see everyone next week.
"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-podcast-clip-pick"
    assert {t["name"] for t in TOOL_SPEC} == {
        "pick_highlight_clips",
        "score_clip_window",
        "export_clip_edl",
        "generate_clip_captions",
    }


def test_pick_highlight_clips_finds_non_overlapping_top_windows() -> None:
    res = pick_highlight_clips(SAMPLE_TRANSCRIPT, min_clip_sec=25.0, max_clip_sec=50.0, top_k=2)
    assert res["clip_count"] == 2
    c1, c2 = res["clips"]
    assert c1["end_sec"] <= c2["start_sec"]
    assert max(c1["score"], c2["score"]) >= 70.0


def test_score_clip_window_breakdown() -> None:
    scored = score_clip_window(SAMPLE_TRANSCRIPT, start_sec=0.0, end_sec=42.0)
    assert scored["hook_score"] > 20.0
    assert scored["insight_score"] > 0.0
    assert scored["numeric_score"] > 0.0
    assert scored["closure_score"] == 12.0


def test_export_clip_edl_markdown() -> None:
    edl = export_clip_edl(SAMPLE_TRANSCRIPT, title="Ep 22 Clips", min_clip_sec=25.0, max_clip_sec=55.0, top_k=2)
    assert "# Ep 22 Clips" in edl["markdown"]
    assert "| # | Range |" in edl["markdown"]
    assert edl["clip_count"] == 2


def test_generate_clip_captions_srt_and_vtt() -> None:
    srt = generate_clip_captions(SAMPLE_TRANSCRIPT, start_sec=70.0, end_sec=100.0, output_format="srt")
    assert srt["cue_count"] == 1
    assert "00:00:00,000 --> 00:00:30,000" in srt["content"]

    vtt = generate_clip_captions(SAMPLE_TRANSCRIPT, start_sec=0.0, end_sec=42.0, output_format="vtt", include_speaker=False)
    assert vtt["content"].startswith("WEBVTT")
    assert "Host:" not in vtt["content"]


def test_pick_clips_no_matching_window() -> None:
    res = pick_highlight_clips(SAMPLE_TRANSCRIPT, min_clip_sec=500.0, max_clip_sec=600.0)
    assert res["clip_count"] == 0


def test_chinese_clip_scoring_works() -> None:
    zh = (
        "[00:00 - 00:18] 主播：为什么很多播客前30秒会流失听众？\n"
        "[00:18 - 00:40] 嘉宾：因为核心原则是开场直给结论，这样留存率能提升40%！\n"
    )
    res = pick_highlight_clips(zh, min_clip_sec=20.0, max_clip_sec=50.0, top_k=1)
    assert res["clip_count"] == 1
    assert res["clips"][0]["score"] >= 65.0


def test_handle_tool_call_and_errors() -> None:
    out = handle_tool_call("pick_highlight_clips", {"transcript": SAMPLE_TRANSCRIPT, "top_k": 1})
    assert out["clip_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="greater than"):
        score_clip_window(SAMPLE_TRANSCRIPT, start_sec=30.0, end_sec=10.0)
    with pytest.raises(ValueError, match="Unsupported output_format"):
        generate_clip_captions(SAMPLE_TRANSCRIPT, 0.0, 40.0, output_format="ass")
