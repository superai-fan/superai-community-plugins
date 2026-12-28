"""Unit tests for podcast-rss-tags."""

from __future__ import annotations

import pytest

from src.podcast_rss_tags import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_podcast_rss_tags,
    extract_namespace_summary,
    handle_tool_call,
    score_podcast20_adoption,
    validate_itunes_categories,
)

GOOD_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"
     xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
     xmlns:podcast="https://podcastindex.org/namespace/1.0">
  <channel>
    <title>Signal Craft</title>
    <itunes:author>Audio Lab</itunes:author>
    <itunes:explicit>false</itunes:explicit>
    <itunes:type>episodic</itunes:type>
    <itunes:image href="https://example.org/cover.jpg" />
    <itunes:category text="Technology">
      <itunes:category text="Podcasting" />
    </itunes:category>
    <podcast:locked>yes</podcast:locked>
    <podcast:guid>123e4567-e89b-12d3-a456-426614174000</podcast:guid>
    <item>
      <title>Episode 1</title>
      <itunes:episodeType>full</itunes:episodeType>
      <itunes:season>1</itunes:season>
      <itunes:episode>1</itunes:episode>
      <itunes:explicit>false</itunes:explicit>
      <podcast:transcript url="https://example.org/ep1.vtt" type="text/vtt" />
      <podcast:chapters url="https://example.org/ep1-chapters.json" type="application/json+chapters" />
    </item>
  </channel>
</rss>
"""

BAD_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"
     xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"
     xmlns:podcast="https://podcastindex.org/namespace/1.0">
  <channel>
    <title>Broken Show</title>
    <itunes:category text="UnknownCat" />
    <itunes:explicit>maybe</itunes:explicit>
    <itunes:type>daily</itunes:type>
    <itunes:image href="http://example.org/insecure.png" />
    <podcast:locked>always</podcast:locked>
    <podcast:guid>not-a-uuid</podcast:guid>
    <item>
      <title>Bad Ep</title>
      <itunes:episodeType>special</itunes:episodeType>
      <itunes:season>0</itunes:season>
      <itunes:explicit>invalid</itunes:explicit>
      <podcast:transcript url="http://example.org/t.bin" type="application/octet-stream" />
    </item>
  </channel>
</rss>
"""


def test_good_feed_passes_all_checks():
    res = audit_podcast_rss_tags(GOOD_FEED)
    assert res["passed"] is True
    assert res["error_count"] == 0
    assert res["warning_count"] == 0
    assert res["episode_count"] == 1


def test_bad_feed_flags_errors_and_warnings():
    res = audit_podcast_rss_tags(BAD_FEED, require_https=True)
    assert res["passed"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {
        "non_standard_category",
        "invalid_itunes_explicit",
        "invalid_itunes_type",
        "invalid_artwork_url",
        "invalid_podcast_locked",
        "invalid_podcast_guid",
        "invalid_episode_type",
        "invalid_season_number",
        "invalid_item_explicit",
        "invalid_transcript_url",
        "invalid_transcript_mime",
    }.issubset(codes)


def test_validate_itunes_categories_good_and_bad():
    good = validate_itunes_categories(GOOD_FEED)
    assert good["all_valid"] is True
    assert good["categories"][0]["subcategories"] == ["Podcasting"]
    bad = validate_itunes_categories(BAD_FEED)
    assert bad["all_valid"] is False
    assert "UnknownCat" in bad["invalid_categories"]


def test_score_podcast20_adoption():
    good_score = score_podcast20_adoption(GOOD_FEED)
    assert good_score["adoption_score"] > 40.0
    assert "locked" in good_score["present_channel_tags"]
    assert good_score["item_tag_counts"]["transcript"] == 1
    assert good_score["item_tag_counts"]["chapters"] == 1


def test_extract_namespace_summary():
    summary = extract_namespace_summary(GOOD_FEED)
    assert summary["channel_title"] == "Signal Craft"
    assert summary["itunes_author"] == "Audio Lab"
    assert summary["episode_count"] == 1
    assert summary["episodes"][0]["has_chapters"] is True


def test_missing_required_channel_tags_errors():
    minimal = '<rss version="2.0"><channel><title>Bare</title></channel></rss>'
    res = audit_podcast_rss_tags(minimal)
    assert res["passed"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "missing_itunes_category" in codes
    assert "missing_itunes_explicit" in codes


def test_rejects_doctype_and_entity():
    with pytest.raises(ValueError, match="DOCTYPE"):
        audit_podcast_rss_tags('<!DOCTYPE rss [<!ELEMENT rss ANY>]><rss><channel/></rss>')
    with pytest.raises(ValueError, match="ENTITY"):
        validate_itunes_categories('<!ENTITY a "b"><rss><channel/></rss>')


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-podcast-rss-tags"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("score_podcast20_adoption", {"xml_content": GOOD_FEED})
    assert "adoption_score" in out
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="Invalid XML"):
        audit_podcast_rss_tags("<rss><unclosed>")
