"""Unit tests for podcast-show-pack plugin."""

from __future__ import annotations

import pytest

from src import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_show_pack,
    extract_pull_quotes,
    extract_seo_keywords,
    format_link_cards,
    handle_tool_call,
)

SAMPLE_TRANSCRIPT = """[00:00] Host: Welcome to Signal Craft! Today we unpack offline audio loudness normalization.
[01:45] Guest: The most important lesson is that consistent loudness saves listeners from ear fatigue by 40%.
[03:30] Host: Always measure true peak headroom before publishing your podcast episode!
[05:10] Guest: Subtitle readability matters just as much as audio clarity because viewers watch muted.
"""

SAMPLE_LINKS = [
    {"title": "Episode Notes", "url": "https://example.org/ep14", "description": "Full scripts and diagrams."},
    {"title": "Legacy Spec", "url": "http://example.org/old", "description": "Archived reference."},
]


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-podcast-show-pack"
    assert {t["name"] for t in TOOL_SPEC} == {
        "build_show_pack",
        "extract_pull_quotes",
        "extract_seo_keywords",
        "format_link_cards",
    }


def test_extract_pull_quotes_scores_high_signal_lines() -> None:
    res = extract_pull_quotes(SAMPLE_TRANSCRIPT, max_quotes=2)
    assert res["quote_count"] == 2
    assert res["quotes"][0]["start_sec"] <= res["quotes"][1]["start_sec"]
    assert any("40%" in q["quote"] or "important" in q["quote"].lower() for q in res["quotes"])


def test_extract_seo_keywords_bilingual() -> None:
    text = "Podcast loudness normalization improves podcast audio quality. 音频响度质检与字幕可读性优化非常重要。"
    seo = extract_seo_keywords(text, max_keywords=6)
    assert seo["keyword_count"] == 6
    assert any(k["keyword"] == "podcast" for k in seo["keywords"])
    assert all(tag.startswith("#") for tag in seo["hashtags"])
    assert len(seo["meta_description"]) > 10


def test_format_link_cards_validates_https() -> None:
    res = format_link_cards(SAMPLE_LINKS, require_https=True)
    assert res["card_count"] == 2
    assert res["warning_count"] == 1
    assert "insecure HTTP" in res["warnings"][0]
    assert "[Episode Notes](https://example.org/ep14)" in res["markdown"]
    assert 'href="https://example.org/ep14"' in res["html"]


def test_build_show_pack_auto_chapters_and_html() -> None:
    pack = build_show_pack(
        title="Loudness & Subtitles",
        transcript=SAMPLE_TRANSCRIPT,
        episode_number=14,
        guests=["Dr. Lin", "Alex Rivera"],
        links=SAMPLE_LINKS,
    )
    assert pack["heading"] == "Episode 14: Loudness & Subtitles"
    assert pack["chapter_count"] >= 3
    assert "# Episode 14: Loudness & Subtitles" in pack["markdown"]
    assert "**Guests:** Dr. Lin, Alex Rivera" in pack["markdown"]
    assert "## Timestamps" in pack["markdown"]
    assert "## Highlight Quotes" in pack["markdown"]
    assert '<section class="show-pack">' in pack["html"]


def test_build_show_pack_with_explicit_chapters() -> None:
    chapters = [
        {"timestamp": "02:00", "title": "Deep Dive"},
        {"timestamp": "00:00", "title": "Opening"},
    ]
    pack = build_show_pack(title="Ordered Test", transcript=SAMPLE_TRANSCRIPT, chapters=chapters)
    assert pack["chapters"][0]["title"] == "Opening"
    assert pack["chapters"][1]["title"] == "Deep Dive"


def test_format_link_cards_skips_invalid_urls() -> None:
    bad_links = [{"title": "Missing"}, {"title": "Bad", "url": "ftp://example.org/file"}]
    res = format_link_cards(bad_links)
    assert res["card_count"] == 0
    assert res["warning_count"] == 2


def test_handle_tool_call_and_error_cases() -> None:
    out = handle_tool_call("extract_seo_keywords", {"text": "Offline pure Python audio toolkit."})
    assert out["keyword_count"] >= 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="non-empty"):
        extract_pull_quotes("  ")
    with pytest.raises(ValueError, match="non-empty"):
        extract_seo_keywords("  ")
