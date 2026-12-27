"""Unit tests for podcast-rss-lint plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_podcast_rss,
    extract_episodes,
    generate_podcast_rss,
    handle_tool_call,
    lint_show_notes,
)

VALID_EPISODES = [
    {
        "title": "Episode 1: Audio Basics",
        "guid": "ep-001",
        "pub_date": "Mon, 01 Jun 2026 09:00:00 GMT",
        "description": "Deep dive into WAV DSP.\n00:00 Intro\n01:30 Normalization\n05:00 Summary\nhttps://example.org/notes",
        "enclosure_url": "https://example.org/audio/ep1.mp3",
        "enclosure_length": 4812000,
        "enclosure_type": "audio/mpeg",
        "duration": "08:45",
        "chapters_url": "https://example.org/chapters/ep1.json",
    },
    {
        "title": "Episode 2: Subtitle Sync",
        "guid": "ep-002",
        "pub_date": "Mon, 08 Jun 2026 09:00:00 GMT",
        "description": "Aligning bilingual subtitles offline with clean dynamic programming workflows.",
        "enclosure_url": "https://example.org/audio/ep2.m4a",
        "enclosure_length": 6123000,
        "enclosure_type": "audio/mp4",
        "duration": "720",
    },
]


def _make_valid_feed() -> str:
    res = generate_podcast_rss(
        title="Signal Notes",
        link="https://example.org/signal",
        description="Weekly engineering discussions on pure Python audio tooling.",
        language="en",
        author="Signal Team",
        category="Technology",
        image_url="https://example.org/cover.jpg",
        explicit=False,
        owner_name="Signal Team",
        owner_email="podcast@example.org",
        episodes=VALID_EPISODES,
    )
    return res["xml"]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-podcast-rss-lint"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_podcast_rss",
        "extract_episodes",
        "lint_show_notes",
        "generate_podcast_rss",
    }


def test_generate_and_audit_valid_feed() -> None:
    xml_feed = _make_valid_feed()
    report = audit_podcast_rss(xml_feed)
    assert report["passed"] is True
    assert report["error_count"] == 0
    assert report["warning_count"] == 0
    assert report["readiness_score"] == 100
    assert report["episode_count"] == 2
    assert report["unique_guid_count"] == 2


def test_extract_episodes_and_inline_chapters() -> None:
    xml_feed = _make_valid_feed()
    parsed = extract_episodes(xml_feed)
    assert parsed["channel_title"] == "Signal Notes"
    assert parsed["episode_count"] == 2
    assert parsed["total_duration_sec"] == 525 + 720
    ep1 = parsed["episodes"][0]
    assert ep1["chapters_url"] == "https://example.org/chapters/ep1.json"
    assert len(ep1["inline_chapters"]) == 3
    assert ep1["inline_chapters"][1]["start_sec"] == 90


def test_detect_duplicate_guid_and_bad_enclosure() -> None:
    bad_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
      <channel>
        <title>Bad Feed</title>
        <link>http://example.org/bad</link>
        <description>Too short</description>
        <item>
          <title>Ep A</title>
          <guid>dup-guid</guid>
          <pubDate>not-a-date</pubDate>
          <enclosure url="http://example.org/a.mp3" length="0" type="text/plain"/>
          <itunes:duration>10:99</itunes:duration>
        </item>
        <item>
          <title>Ep B</title>
          <guid>dup-guid</guid>
        </item>
      </channel>
    </rss>"""
    report = audit_podcast_rss(bad_xml)
    assert report["passed"] is False
    codes = {i["code"] for i in report["issues"]}
    assert "duplicate_guid" in codes
    assert "invalid_enclosure_length" in codes
    assert "unexpected_enclosure_type" in codes
    assert "invalid_duration" in codes
    assert "invalid_pubdate" in codes
    assert "missing_enclosure" in codes
    assert "missing_language" in codes
    assert "missing_cover_art" in codes


def test_lint_show_notes_chapters_and_unsafe_html() -> None:
    notes = (
        "Show notes with http://example.org/legacy link and <script>alert(1)</script>.\n"
        "02:00 Second chapter\n"
        "01:00 Out of order chapter\n"
        "12:00 Past duration chapter"
    )
    res = lint_show_notes(notes, duration_sec=600)
    assert res["passed"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "unsafe_html_tag" in codes
    assert "insecure_link" in codes
    assert "chapter_out_of_order" in codes
    assert "chapter_past_duration" in codes


def test_rejects_doctype_entity_and_malformed_xml() -> None:
    with pytest.raises(ValueError, match="DOCTYPE/ENTITY"):
        audit_podcast_rss("<!DOCTYPE rss [<!ENTITY x 'test'>]><rss><channel/></rss>")
    with pytest.raises(ValueError, match="Invalid RSS XML"):
        audit_podcast_rss("<rss><unclosed>")


def test_generate_escapes_xml_special_chars() -> None:
    res = generate_podcast_rss(
        title="R&D Audio <Lab>",
        link="https://example.org/rd",
        description="Testing & escaping <tags>.",
        episodes=[],
    )
    assert "&amp;" in res["xml"]
    assert "&lt;Lab&gt;" in res["xml"]
    report = audit_podcast_rss(res["xml"])
    assert any(i["code"] == "no_episodes" for i in report["issues"])


def test_handle_tool_call_dispatch_and_errors() -> None:
    xml_feed = _make_valid_feed()
    res = handle_tool_call("extract_episodes", {"xml_content": xml_feed})
    assert res["episode_count"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        extract_episodes("  ")
