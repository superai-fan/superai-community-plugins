"""Unit tests for podcast-rss-merge."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import pytest

from src.podcast_rss_merge import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_enclosure_links,
    dedupe_feed_episodes,
    handle_tool_call,
    merge_podcast_feeds,
    summarize_multi_feed_stats,
)

FEED_ALPHA = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Alpha Tech</title>
    <link>https://example.org/alpha</link>
    <description>Systems &amp; Audio</description>
    <item>
      <title>Ep 1: Intro &amp; Setup</title>
      <guid>alpha-001</guid>
      <pubDate>Mon, 01 Jun 2026 08:00:00 GMT</pubDate>
      <itunes:duration>00:30:00</itunes:duration>
      <enclosure url="https://example.org/audio/alpha-1.mp3" length="123456" type="audio/mpeg" />
    </item>
    <item>
      <title>Ep 2: Crosspost Special</title>
      <guid>shared-guid-99</guid>
      <pubDate>Wed, 10 Jun 2026 09:00:00 GMT</pubDate>
      <itunes:duration>1800</itunes:duration>
      <enclosure url="https://example.org/audio/shared.mp3" length="222222" type="audio/mpeg" />
    </item>
  </channel>
</rss>
"""

FEED_BETA = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Beta Sound</title>
    <link>https://example.com/beta</link>
    <description>Sound design show</description>
    <item>
      <title>Bonus Crosspost</title>
      <guid>SHARED-GUID-99</guid>
      <pubDate>Tue, 09 Jun 2026 12:00:00 GMT</pubDate>
      <itunes:duration>30:00</itunes:duration>
      <enclosure url="https://example.com/audio/beta-dup.mp3" length="222222" type="audio/mpeg" />
    </item>
    <item>
      <title>Newest Release</title>
      <guid>beta-002</guid>
      <pubDate>Fri, 12 Jun 2026 10:00:00 GMT</pubDate>
      <itunes:duration>01:00:00</itunes:duration>
      <enclosure url="https://example.com/audio/beta-2.m4a?utm=feed" length="987654" type="audio/mp4" />
    </item>
  </channel>
</rss>
"""


def test_merge_chronological_prefix_and_xml_valid():
    res = merge_podcast_feeds(
        feeds=[
            {"xml_content": FEED_ALPHA},
            {"show_name": "Beta Lab", "xml_content": FEED_BETA},
        ],
        master_title="All Shows & Extras",
    )
    assert res["feed_count"] == 2
    assert res["input_episode_count"] == 4
    assert res["merged_episode_count"] == 3
    assert res["duplicate_count"] == 1
    titles = [ep["merged_title"] for ep in res["episodes"]]
    assert titles == [
        "[Beta Lab] Newest Release",
        "[Alpha Tech] Ep 2: Crosspost Special",
        "[Alpha Tech] Ep 1: Intro & Setup",
    ]
    parsed = ET.fromstring(res["merged_xml"])
    channel = parsed.find("channel")
    assert channel is not None
    assert channel.find("title").text == "All Shows & Extras"
    assert len(channel.findall("item")) == 3


def test_dedupe_by_guid_case_insensitive():
    res = dedupe_feed_episodes(
        feeds=[
            {"xml_content": FEED_ALPHA},
            {"xml_content": FEED_BETA},
        ],
        strategy="guid",
    )
    assert res["total_scanned"] == 4
    assert res["unique_count"] == 3
    assert res["duplicate_count"] == 1
    assert res["duplicates"][0]["reason"] == "duplicate_guid"


def test_dedupe_by_normalized_enclosure_url():
    other = FEED_BETA.replace("SHARED-GUID-99", "beta-different-guid").replace(
        "https://example.com/audio/beta-dup.mp3",
        "https://example.org/audio/shared.mp3?token=abc",
    )
    res = dedupe_feed_episodes(
        feeds=[
            {"xml_content": FEED_ALPHA},
            {"xml_content": other},
        ],
        strategy="url",
    )
    assert res["unique_count"] == 3
    assert res["duplicate_count"] == 1
    assert res["duplicates"][0]["reason"] == "duplicate_enclosure_url"


def test_summarize_multi_feed_stats():
    res = summarize_multi_feed_stats(
        feeds=[
            {"xml_content": FEED_ALPHA},
            {"xml_content": FEED_BETA},
        ]
    )
    assert res["feed_count"] == 2
    assert res["total_episodes"] == 4
    assert res["unique_episodes"] == 3
    assert res["duplicate_count"] == 1
    assert res["total_duration_seconds"] == 9000
    assert res["total_duration_hms"] == "02:30:00"
    assert res["earliest_pubdate"].startswith("2026-06-01")
    assert res["latest_pubdate"].startswith("2026-06-12")
    assert len(res["shows"]) == 2


def test_audit_enclosure_links_valid_rfc2606():
    res = audit_enclosure_links(
        feeds=[
            {"xml_content": FEED_ALPHA},
            {"xml_content": FEED_BETA},
        ],
        require_https=True,
        require_rfc2606_only=True,
    )
    assert res["episodes_checked"] == 4
    assert res["valid_count"] == 4
    assert res["issue_count"] == 0
    assert res["all_valid"] is True


def test_audit_enclosure_links_flags_http_mime_and_length():
    bad_feed = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><title>Bad</title>
      <item>
        <title>Broken Audio</title>
        <enclosure url="http://nonrfc.invalidhost.test/a.bin" length="0" type="application/octet-stream" />
      </item>
      <item>
        <title>No Enclosure</title>
      </item>
    </channel></rss>"""
    res = audit_enclosure_links(
        feeds=[{"xml_content": bad_feed}],
        require_https=True,
        require_rfc2606_only=True,
    )
    assert res["episodes_checked"] == 2
    assert res["valid_count"] == 0
    assert res["all_valid"] is False
    codes_first = set(res["issues"][0]["codes"])
    assert {"insecure_http_enclosure", "unexpected_mime_type", "invalid_length"}.issubset(codes_first)
    assert "missing_enclosure_url" in res["issues"][1]["codes"]


def test_rejects_doctype_and_entity_declarations():
    evil_doctype = '<!DOCTYPE rss [<!ELEMENT rss ANY>]><rss version="2.0"><channel/></rss>'
    with pytest.raises(ValueError, match="DOCTYPE"):
        merge_podcast_feeds([{"xml_content": evil_doctype}])
    evil_entity = '<!ENTITY x "boom"><rss version="2.0"><channel/></rss>'
    with pytest.raises(ValueError, match="ENTITY"):
        dedupe_feed_episodes([{"xml_content": evil_entity}])


def test_handle_tool_call_dispatch_and_errors():
    assert PLUGIN_ID == "superai-podcast-rss-merge"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("summarize_multi_feed_stats", {"feeds": [{"xml_content": FEED_ALPHA}]})
    assert out["total_episodes"] == 2
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("does_not_exist", {})
    with pytest.raises(ValueError, match="positive integer"):
        merge_podcast_feeds([{"xml_content": FEED_ALPHA}], max_items=0)
