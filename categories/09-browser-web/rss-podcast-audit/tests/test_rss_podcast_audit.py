"""Tests for rss-podcast-audit plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import rss_podcast_audit as mod

GOOD_PODCAST = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="urn:itunes:podcast">
  <channel>
    <title>Offline Tech Radio</title>
    <description>Weekly conversations on zero-trust software engineering.</description>
    <link>https://example.com/podcast</link>
    <language>en-us</language>
    <itunes:author>Alex Doe</itunes:author>
    <itunes:explicit>false</itunes:explicit>
    <itunes:category text="Technology" />
    <itunes:image href="https://cdn.example.com/cover.jpg" />
    <item>
      <title>Episode 1: Local First</title>
      <guid>ep-001</guid>
      <pubDate>Tue, 10 Mar 2026 12:00:00 GMT</pubDate>
      <itunes:duration>42:30</itunes:duration>
      <enclosure url="https://cdn.example.com/ep1.mp3" length="30480000" type="audio/mpeg" />
    </item>
    <item>
      <title>Episode 2: Pure Stdlib</title>
      <guid>ep-002</guid>
      <pubDate>Tue, 17 Mar 2026 12:00:00 GMT</pubDate>
      <itunes:duration>01:05:00</itunes:duration>
      <enclosure url="https://cdn.example.com/ep2.mp3" length="45000000" type="audio/mpeg" />
    </item>
  </channel>
</rss>
"""

BAD_PODCAST = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:itunes="urn:itunes:podcast">
  <channel>
    <title>Broken Show</title>
    <itunes:explicit>maybe</itunes:explicit>
    <item>
      <title>Ep A</title>
      <guid>dup</guid>
      <itunes:duration>bad:time</itunes:duration>
      <enclosure url="http://cdn.example.com/a.bin" length="0" type="application/octet-stream" />
    </item>
    <item>
      <title>Ep B</title>
      <guid>dup</guid>
      <pubDate>not-a-date</pubDate>
    </item>
  </channel>
</rss>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-rss-podcast-audit"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_podcast_feed_and_stats() -> None:
    parsed = mod.parse_podcast_feed(GOOD_PODCAST)
    assert parsed["show"]["title"] == "Offline Tech Radio"
    assert parsed["episode_count"] == 2

    stats = mod.summarize_podcast_stats(GOOD_PODCAST)
    assert stats["total_duration_seconds"] == 2550 + 3900
    assert stats["total_audio_bytes"] == 75480000


def test_audit_podcast_feed_ready_and_broken() -> None:
    good = mod.audit_podcast_feed(GOOD_PODCAST)
    assert good["directory_ready"] is True
    assert good["score"] == 100
    assert good["grade"] == "A"

    bad = mod.audit_podcast_feed(BAD_PODCAST)
    codes = {f["code"] for f in bad["findings"]}
    assert bad["directory_ready"] is False
    assert {
        "missing_show_description",
        "invalid_explicit_flag",
        "invalid_duration",
        "duplicate_guid",
        "invalid_pub_date",
        "missing_enclosure",
        "invalid_enclosure_length",
    }.issubset(codes)


def test_parse_duration_seconds_formats() -> None:
    assert mod.parse_duration_seconds("01:02:03")["seconds"] == 3723
    assert mod.parse_duration_seconds("15:20")["seconds"] == 920
    assert mod.parse_duration_seconds("300")["seconds"] == 300
    assert mod.parse_duration_seconds("bad")["valid"] is False


def test_validate_episode_enclosures() -> None:
    res = mod.validate_episode_enclosures(GOOD_PODCAST)
    assert res["valid_enclosure_count"] == 2
    assert res["issue_count"] == 0


def test_rejects_xml_doctype_entity() -> None:
    evil = '<!DOCTYPE rss [<!ENTITY e "1">]><rss><channel><title>&e;</title></channel></rss>'
    res = mod.handle_tool("parse_podcast_feed", {"xml": evil})
    assert res["ok"] is False
    assert "DOCTYPE" in res["error"]


def test_non_rss_root_rejected() -> None:
    assert mod.handle_tool("parse_podcast_feed", {"xml": "<feed></feed>"})["ok"] is False


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_podcast_feed", {"xml": "<broken"})["ok"] is False
    assert mod.handle_tool("parse_duration_seconds", {"value": ""})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"value": "02:00:00"})
    assert mod.main(["--tool", "parse_duration_seconds", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["seconds"] == 7200
