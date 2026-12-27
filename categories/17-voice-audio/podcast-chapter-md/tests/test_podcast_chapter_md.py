"""Unit tests for podcast-chapter-md."""

from __future__ import annotations

import json
import pytest

from src.podcast_chapter_md import (
    PLUGIN_ID,
    TOOL_SPEC,
    convert_chapters,
    export_all_chapter_formats,
    handle_tool_call,
    parse_chapter_text,
    validate_chapters_spec,
)

SAMPLE_YT = """00:00 Intro & Welcome
01:30 Architecture Overview
05:45 Live Demo
"""


def test_parse_youtube_and_convert_to_podcast20_json():
    res = convert_chapters(SAMPLE_YT, target_format="podcast20_json", title="Ep 42")
    assert res["source_format"] == "youtube"
    data = json.loads(res["output"])
    assert data["version"] == "1.2.0"
    assert data["title"] == "Ep 42"
    assert len(data["chapters"]) == 3
    assert data["chapters"][1] == {"startTime": 90.0, "title": "Architecture Overview"}


def test_convert_markdown_to_webvtt():
    md = "- 00:00 — Opening\n- 00:45 — Topic A\n- 02:10 — Closing\n"
    res = convert_chapters(md, target_format="webvtt", total_duration="03:00")
    assert res["source_format"] == "markdown"
    assert res["output"].startswith("WEBVTT\n\n")
    assert "00:00:00.000 --> 00:00:45.000" in res["output"]
    assert "00:02:10.000 --> 00:03:00.000" in res["output"]


def test_parse_podcast20_json_preserves_optional_fields():
    raw = json.dumps({
        "version": "1.2.0",
        "chapters": [
            {"startTime": 0, "title": "Start", "url": "https://example.org/notes"},
            {"startTime": 60, "title": "Main", "img": "https://example.org/ch2.png"},
        ],
    })
    parsed = parse_chapter_text(raw)
    assert parsed["source_format"] == "podcast20_json"
    assert parsed["chapters"][0]["url"] == "https://example.org/notes"
    assert parsed["chapters"][1]["img"] == "https://example.org/ch2.png"


def test_export_all_chapter_formats():
    bundle = export_all_chapter_formats(SAMPLE_YT, total_duration="08:00")
    assert set(bundle["outputs"].keys()) == {"markdown", "youtube", "podcast20_json", "webvtt"}
    assert "00:00 Intro & Welcome" in bundle["outputs"]["youtube"]
    assert "- 01:30 — Architecture Overview" in bundle["outputs"]["markdown"]


def test_validate_chapters_spec_clean_passes():
    rep = validate_chapters_spec(SAMPLE_YT, total_duration="08:00")
    assert rep["passed"] is True
    assert rep["error_count"] == 0
    assert rep["warning_count"] == 0


def test_validate_chapters_spec_flags_rules():
    bad = "00:15 Intro\n00:20 Too Soon\n00:18 Reversed\n"
    rep = validate_chapters_spec(bad, total_duration="00:19")
    assert rep["passed"] is False
    codes = {i["code"] for i in rep["issues"]}
    assert "must_start_at_zero" in codes
    assert "chapter_too_short" in codes
    assert "non_ascending_start" in codes
    assert "past_total_duration" in codes


def test_roundtrip_webvtt_to_youtube():
    vtt = "WEBVTT\n\n00:00:00.000 --> 00:01:00.000\nStart\n\n01:05:10.000 --> 01:10:00.000\nHour Mark\n"
    res = convert_chapters(vtt, target_format="youtube")
    assert res["source_format"] == "webvtt"
    assert "00:00:00 Start" in res["output"]
    assert "01:05:10 Hour Mark" in res["output"]


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-podcast-chapter-md"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("parse_chapter_text", {"content": SAMPLE_YT})
    assert out["chapter_count"] == 3
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Unsupported target_format"):
        convert_chapters(SAMPLE_YT, target_format="xml")
