"""Unit tests for superai-status-rss-parse."""

from __future__ import annotations

import pytest

from src.status_rss_parse import (
    PLUGIN_ID,
    TOOL_SPEC,
    aggregate_vendor_feeds,
    filter_active_incidents,
    handle_tool_call,
    main,
    parse_status_feed,
    render_status_board_md,
)

RSS_SAMPLE = """<rss version="2.0"><channel>
  <item>
    <guid>inc-1</guid>
    <title>API Partial Outage</title>
    <link>https://status.example.test/incidents/1</link>
    <pubDate>2026-10-01T10:00:00Z</pubDate>
    <description>Investigating elevated error rates.</description>
  </item>
  <item>
    <guid>inc-1</guid>
    <title>API Resolved</title>
    <link>https://status.example.test/incidents/1</link>
    <pubDate>2026-10-01T11:00:00Z</pubDate>
    <description>Issue resolved and systems operational.</description>
  </item>
</channel></rss>"""

ATOM_SAMPLE = """<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>atom-99</id>
    <title>Edge Major Outage</title>
    <link href="https://status.example.org/incidents/99"/>
    <updated>2026-10-01T12:00:00Z</updated>
    <summary>Complete outage affecting EU edge nodes.</summary>
  </entry>
</feed>"""


def test_parse_rss_feed():
    parsed = parse_status_feed("alpha", RSS_SAMPLE)
    assert parsed["format"] == "rss2"
    assert parsed["entry_count"] == 2
    assert parsed["entries"][0]["status"] == "partial_outage"
    assert parsed["entries"][1]["status"] == "resolved"


def test_parse_atom_feed():
    parsed = parse_status_feed("beta", ATOM_SAMPLE)
    assert parsed["format"] == "atom"
    assert parsed["entry_count"] == 1
    assert parsed["entries"][0]["status"] == "major_outage"
    assert parsed["entries"][0]["link"] == "https://status.example.org/incidents/99"


def test_aggregate_vendor_feeds_dedups_newer():
    agg = aggregate_vendor_feeds([
        {"vendor": "alpha", "xml_text": RSS_SAMPLE},
        {"vendor": "beta", "xml_text": ATOM_SAMPLE},
    ])
    assert agg["vendor_count"] == 2
    assert agg["unique_incident_count"] == 2
    assert agg["duplicates_dropped"] == 1
    assert agg["vendor_health"]["alpha"] == "operational"
    assert agg["vendor_health"]["beta"] == "major_outage"


def test_filter_active_incidents():
    agg = aggregate_vendor_feeds([
        {"vendor": "alpha", "xml_text": RSS_SAMPLE},
        {"vendor": "beta", "xml_text": ATOM_SAMPLE},
    ])
    active = filter_active_incidents(agg["incidents"])
    assert active["active_count"] == 1
    assert active["active_incidents"][0]["vendor"] == "beta"


def test_render_status_board_md():
    board = render_status_board_md([
        {"vendor": "alpha", "xml_text": RSS_SAMPLE},
        {"vendor": "beta", "xml_text": ATOM_SAMPLE},
    ], title="Upstream Health")
    assert "# Upstream Health" in board["markdown"]
    assert "MAJOR_OUTAGE" in board["markdown"]
    assert "beta" in board["markdown"]


def test_invalid_xml_and_root_rejected():
    with pytest.raises(ValueError):
        parse_status_feed("alpha", "<broken")
    with pytest.raises(ValueError):
        parse_status_feed("alpha", "<html/>")
    with pytest.raises(ValueError):
        aggregate_vendor_feeds([])


def test_html_stripped_from_summary():
    xml = "<rss><channel><item><guid>x</guid><title>Slow</title><description>&lt;b&gt;Degraded&lt;/b&gt; queue</description></item></channel></rss>"
    entry = parse_status_feed("v", xml)["entries"][0]
    assert "<b>" not in entry["summary"]
    assert "Degraded queue" in entry["summary"]


def test_dispatch_and_cli(capsys):
    assert PLUGIN_ID == "superai-status-rss-parse"
    assert len(TOOL_SPEC) == 4
    ok = handle_tool_call("parse_status_feed", {"vendor": "beta", "xml_text": ATOM_SAMPLE})
    assert ok["ok"] is True
    assert handle_tool_call("unknown", {})["ok"] is False
    assert main(["--list-tools"]) == 0
    assert PLUGIN_ID in capsys.readouterr().out
