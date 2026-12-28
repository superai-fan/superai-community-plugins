"""Unit tests for podcast-rss-size."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import pytest

from src.podcast_rss_size import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_feed_byte_size,
    find_bloated_episodes,
    handle_tool_call,
    plan_archive_truncation,
    prune_feed_to_budget,
)


def _make_feed(bloat_repeat: int = 20) -> str:
    bloat = "<p><strong>Show notes</strong> " + ("audio " * bloat_repeat) + "</p>"
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Bytes Radio</title>
    <link>https://example.org/bytes</link>
    <description>Feed sizing show</description>
    <item>
      <title>Ep 3: Latest</title>
      <guid>ep-3</guid>
      <itunes:episodeType>full</itunes:episodeType>
      <description><![CDATA[{bloat}]]></description>
      <enclosure url="https://example.org/ep3.mp3" length="1000" type="audio/mpeg" />
    </item>
    <item>
      <title>Ep 2: Older</title>
      <guid>ep-2</guid>
      <itunes:episodeType>full</itunes:episodeType>
      <description><![CDATA[{bloat}]]></description>
      <enclosure url="https://example.org/ep2.mp3" length="1000" type="audio/mpeg" />
    </item>
    <item>
      <title>Show Trailer</title>
      <guid>ep-trailer</guid>
      <itunes:episodeType>trailer</itunes:episodeType>
      <description>Short trailer.</description>
      <enclosure url="https://example.org/trailer.mp3" length="500" type="audio/mpeg" />
    </item>
    <item>
      <title>Ep 1: Oldest</title>
      <guid>ep-1</guid>
      <itunes:episodeType>full</itunes:episodeType>
      <description><![CDATA[{bloat}]]></description>
      <enclosure url="https://example.org/ep1.mp3" length="1000" type="audio/mpeg" />
    </item>
  </channel>
</rss>
"""


def test_audit_feed_byte_size_ok_and_over_limit():
    xml = _make_feed(bloat_repeat=10)
    ok = audit_feed_byte_size(xml, warn_bytes=524288, max_bytes=1048576)
    assert ok["status"] == "ok"
    assert ok["passed"] is True
    assert ok["gzip_bytes"] < ok["total_bytes"]
    assert ok["episode_count"] == 4
    over = audit_feed_byte_size(xml, warn_bytes=200, max_bytes=500)
    assert over["status"] == "over_limit"
    assert over["passed"] is False


def test_find_bloated_episodes_ranks_html_overhead():
    xml = _make_feed(bloat_repeat=80)
    res = find_bloated_episodes(xml, top_n=3, bloat_threshold_bytes=400)
    assert res["flagged_count"] == 3
    assert res["potential_html_savings_bytes"] > 0
    assert res["largest_episodes"][0]["item_bytes"] >= res["largest_episodes"][-1]["item_bytes"]


def test_plan_archive_truncation_preserves_trailer_and_latest():
    xml = _make_feed(bloat_repeat=40)
    plan = plan_archive_truncation(xml, target_bytes=1100, keep_latest=1, keep_trailers=True)
    archived_titles = {e["title"] for e in plan["archived_episodes"]}
    assert "Ep 3: Latest" not in archived_titles
    assert "Show Trailer" not in archived_titles
    assert "Ep 1: Oldest" in archived_titles


def test_prune_feed_to_budget_produces_valid_xml():
    xml = _make_feed(bloat_repeat=40)
    pruned = prune_feed_to_budget(xml, target_bytes=1100, keep_latest=1, keep_trailers=True)
    assert pruned["removed_count"] >= 1
    assert pruned["pruned_bytes"] < pruned["original_bytes"]
    root = ET.fromstring(pruned["pruned_xml"])
    channel = root.find("channel")
    assert channel is not None
    titles = [it.find("title").text for it in channel.findall("item")]
    assert "Ep 3: Latest" in titles
    assert "Show Trailer" in titles


def test_plan_no_truncation_needed_when_under_budget():
    xml = _make_feed(bloat_repeat=5)
    plan = plan_archive_truncation(xml, target_bytes=100000)
    assert plan["archive_count"] == 0
    assert plan["meets_budget"] is True


def test_rejects_doctype_and_entity():
    with pytest.raises(ValueError, match="DOCTYPE"):
        audit_feed_byte_size('<!DOCTYPE rss><rss><channel/></rss>')
    with pytest.raises(ValueError, match="ENTITY"):
        find_bloated_episodes('<!ENTITY x "1"><rss><channel/></rss>')


def test_missing_channel_raises():
    with pytest.raises(ValueError, match="channel"):
        audit_feed_byte_size("<rss><empty/></rss>")


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-podcast-rss-size"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_feed_byte_size", {"xml_content": _make_feed(5)})
    assert out["episode_count"] == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="target_bytes"):
        plan_archive_truncation(_make_feed(5), target_bytes=10)
