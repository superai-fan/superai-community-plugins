"""Unit tests for podcast-rss-diff."""

from __future__ import annotations

import pytest

from src.podcast_rss_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_feed_regressions,
    detect_guid_mutations,
    diff_podcast_feeds,
    handle_tool_call,
    render_feed_diff_markdown,
)

OLD_FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Wave Radio</title>
    <description>Audio engineering weekly</description>
    <language>en</language>
    <item>
      <title>Ep 1: Fundamentals</title>
      <guid>ep-001</guid>
      <pubDate>Mon, 01 Jun 2026 08:00:00 GMT</pubDate>
      <itunes:duration>00:25:00</itunes:duration>
      <enclosure url="https://example.org/ep1.mp3" length="100000" type="audio/mpeg" />
    </item>
    <item>
      <title>Ep 2: Loudness</title>
      <guid>ep-002</guid>
      <pubDate>Mon, 08 Jun 2026 08:00:00 GMT</pubDate>
      <itunes:duration>00:30:00</itunes:duration>
      <enclosure url="https://example.org/ep2.mp3" length="200000" type="audio/mpeg" />
    </item>
  </channel>
</rss>
"""

NEW_FEED_CLEAN = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd">
  <channel>
    <title>Wave Radio</title>
    <description>Audio engineering weekly</description>
    <language>en</language>
    <item>
      <title>Ep 1: Fundamentals</title>
      <guid>ep-001</guid>
      <pubDate>Mon, 01 Jun 2026 08:00:00 GMT</pubDate>
      <itunes:duration>00:25:00</itunes:duration>
      <enclosure url="https://example.org/ep1.mp3" length="100000" type="audio/mpeg" />
    </item>
    <item>
      <title>Ep 2: Loudness (Remastered)</title>
      <guid>ep-002</guid>
      <pubDate>Mon, 08 Jun 2026 08:00:00 GMT</pubDate>
      <itunes:duration>00:30:00</itunes:duration>
      <enclosure url="https://example.org/ep2.mp3" length="200000" type="audio/mpeg" />
    </item>
    <item>
      <title>Ep 3: Filters</title>
      <guid>ep-003</guid>
      <pubDate>Mon, 15 Jun 2026 08:00:00 GMT</pubDate>
      <itunes:duration>00:28:00</itunes:duration>
      <enclosure url="https://example.org/ep3.mp3" length="180000" type="audio/mpeg" />
    </item>
  </channel>
</rss>
"""


def test_diff_podcast_feeds_added_and_modified():
    diff = diff_podcast_feeds(OLD_FEED, NEW_FEED_CLEAN)
    assert diff["old_episode_count"] == 2
    assert diff["new_episode_count"] == 3
    assert diff["added_count"] == 1
    assert diff["removed_count"] == 0
    assert diff["modified_count"] == 1
    assert diff["added_episodes"][0]["title"] == "Ep 3: Filters"


def test_clean_update_passes_regression_gate():
    gate = check_feed_regressions(OLD_FEED, NEW_FEED_CLEAN)
    assert gate["passed"] is True
    assert gate["error_count"] == 0
    assert gate["warning_count"] == 0


def test_detect_guid_mutation_by_enclosure_url():
    mutated = OLD_FEED.replace("<guid>ep-001</guid>", "<guid>ep-001-new</guid>")
    mut = detect_guid_mutations(OLD_FEED, mutated)
    assert mut["mutation_count"] == 1
    assert mut["mutations"][0]["matched_by"] == "enclosure_url"
    gate = check_feed_regressions(OLD_FEED, mutated, allow_removals=True)
    assert gate["passed"] is False
    assert any(f["code"] == "guid_mutated" for f in gate["findings"])


def test_regression_flags_removed_episode():
    removed = OLD_FEED.replace(OLD_FEED[OLD_FEED.index("<item>"):OLD_FEED.index("</item>") + 7], "", 1)
    gate = check_feed_regressions(OLD_FEED, removed)
    assert gate["passed"] is False
    assert any(f["code"] == "episode_removed" for f in gate["findings"])


def test_regression_flags_https_downgrade_and_duration_loss():
    broken = OLD_FEED.replace("https://example.org/ep1.mp3", "http://example.org/ep1.mp3").replace(
        "<itunes:duration>00:25:00</itunes:duration>", ""
    )
    gate = check_feed_regressions(OLD_FEED, broken)
    codes = {f["code"] for f in gate["findings"]}
    assert "https_downgrade" in codes
    assert "duration_lost" in codes


def test_render_feed_diff_markdown():
    md = render_feed_diff_markdown(OLD_FEED, NEW_FEED_CLEAN)
    assert md["passed"] is True
    assert "PASS" in md["markdown"]
    assert "No regressions detected." in md["markdown"]


def test_rejects_doctype_and_entity():
    with pytest.raises(ValueError, match="DOCTYPE"):
        diff_podcast_feeds('<!DOCTYPE rss><rss><channel/></rss>', OLD_FEED)
    with pytest.raises(ValueError, match="ENTITY"):
        detect_guid_mutations(OLD_FEED, '<!ENTITY x "1"><rss><channel/></rss>')


def test_handle_tool_call_and_errors():
    assert PLUGIN_ID == "superai-podcast-rss-diff"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("diff_podcast_feeds", {"old_xml": OLD_FEED, "new_xml": NEW_FEED_CLEAN})
    assert out["added_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad_tool", {})
    with pytest.raises(ValueError, match="invalid XML"):
        diff_podcast_feeds("<rss><broken>", OLD_FEED)
