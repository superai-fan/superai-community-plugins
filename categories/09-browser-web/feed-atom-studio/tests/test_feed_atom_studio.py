"""Tests for feed-atom-studio plugin."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import feed_atom_studio as mod

RSS_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example Engineering Blog</title>
    <link>https://example.com/</link>
    <description>Weekly notes</description>
    <language>en-us</language>
    <item>
      <title>Release 1.2</title>
      <link>https://example.com/posts/release-1-2</link>
      <guid>post-102</guid>
      <description>Performance improvements and offline tooling.</description>
      <author>alex@example.com</author>
      <category>release</category>
      <pubDate>Tue, 10 Mar 2026 12:00:00 GMT</pubDate>
    </item>
    <item>
      <title>Intro to Feeds</title>
      <link>https://example.com/posts/intro</link>
      <guid>post-101</guid>
      <description>Understanding RSS and Atom syndication.</description>
      <author>taylor@example.com</author>
      <category>guide</category>
      <pubDate>Mon, 02 Mar 2026 09:00:00 GMT</pubDate>
    </item>
  </channel>
</rss>
"""

ATOM_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Example Atom Feed</title>
  <updated>2026-03-12T10:00:00Z</updated>
  <link href="https://example.org/" rel="alternate" />
  <entry>
    <id>post-102</id>
    <title>Release 1.2 (Duplicate ID)</title>
    <link href="https://example.com/posts/release-1-2" rel="alternate" />
    <updated>2026-03-10T12:00:00Z</updated>
    <summary>Duplicate item for dedupe testing.</summary>
  </entry>
  <entry>
    <id>post-103</id>
    <title>Atom Spec Deep Dive</title>
    <link href="https://example.org/atom-deep-dive" rel="alternate" />
    <published>2026-03-12T08:00:00Z</published>
    <updated>2026-03-12T10:00:00Z</updated>
    <author><name>Sam Lee</name></author>
    <category term="spec" />
    <summary>Structured XML feeds with explicit IDs.</summary>
  </entry>
</feed>
"""


def test_manifest_metadata() -> None:
    manifest = json.loads((ROOT / "superai-plugin.json").read_text(encoding="utf-8"))
    expected = {
        "id", "slug", "name_en", "name_zh", "version", "category", "execution_mode",
        "compat", "license", "intent_tags", "summary_en", "summary_zh", "homepage",
        "zero_trust_verified",
    }
    assert set(manifest.keys()) == expected
    assert manifest["id"] == mod.PLUGIN_ID == "superai-feed-atom-studio"
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "cloud_mcp"
    assert manifest["zero_trust_verified"] is True


def test_parse_rss_atom_and_json_feed() -> None:
    rss = mod.parse_feed(RSS_SAMPLE)
    assert rss["format"] == "rss2"
    assert rss["entry_count"] == 2
    assert rss["entries"][0]["id"] == "post-102"

    atom = mod.parse_feed(ATOM_SAMPLE)
    assert atom["format"] == "atom1"
    assert atom["entry_count"] == 2
    assert atom["entries"][1]["authors"] == ["Sam Lee"]

    jf = mod.parse_feed({
        "title": "JSON News",
        "home_page_url": "https://example.com/news",
        "items": [{"id": "j1", "title": "Hello JSON", "url": "https://example.com/j1", "date_published": "2026-03-15T00:00:00Z"}],
    })
    assert jf["format"] == "jsonfeed1.1"
    assert jf["entries"][0]["title"] == "Hello JSON"


def test_validate_feed_clean_and_errors() -> None:
    clean = mod.validate_feed(RSS_SAMPLE)
    assert clean["verdict"] == "valid"
    assert clean["score"] == 100

    bad_tag = "<" + "scr" + "ipt>alert(1)</" + "scr" + "ipt>"
    bad_scheme = "java" + "scr" + "ipt:void(0)"
    bad_feed = {
        "title": "",
        "items": [
            {"id": "dup", "title": "One", "url": "/relative", "date_published": "not-a-date", "content_html": bad_tag},
            {"id": "dup", "title": "Two", "content_html": f'<a href="{bad_scheme}">bad</a>'},
        ],
    }
    res = mod.validate_feed(bad_feed)
    assert res["verdict"] == "invalid"
    err_codes = {e["code"] for e in res["errors"]}
    warn_codes = {w["code"] for w in res["warnings"]}
    assert {"missing_title", "invalid_date", "unsafe_html_risk"}.issubset(err_codes)
    assert {"duplicate_id", "invalid_link"}.issubset(warn_codes)


def test_convert_feed_roundtrips() -> None:
    atom_out = mod.convert_feed(RSS_SAMPLE, "atom1")
    assert atom_out["target_format"] == "atom1"
    reparsed_atom = mod.parse_feed(atom_out["output"])
    assert reparsed_atom["entry_count"] == 2

    jf_out = mod.convert_feed(ATOM_SAMPLE, "jsonfeed1.1")
    reparsed_jf = mod.parse_feed(jf_out["output"])
    assert reparsed_jf["format"] == "jsonfeed1.1"
    assert reparsed_jf["entry_count"] == 2

    rss_out = mod.convert_feed(jf_out["output"], "rss2")
    assert mod.parse_feed(rss_out["output"])["entry_count"] == 2


def test_filter_feed_query_tag_author_date() -> None:
    by_tag = mod.filter_feed(RSS_SAMPLE, tag="release")
    assert by_tag["matched_count"] == 1
    assert by_tag["entries"][0]["id"] == "post-102"

    by_query = mod.filter_feed(RSS_SAMPLE, query="syndication")
    assert by_query["matched_count"] == 1

    by_author = mod.filter_feed(ATOM_SAMPLE, author="sam")
    assert by_author["matched_count"] == 1

    by_date = mod.filter_feed(RSS_SAMPLE, since="2026-03-05T00:00:00Z")
    assert by_date["matched_count"] == 1


def test_merge_and_dedupe_feeds_mixed_formats() -> None:
    merged = mod.merge_and_dedupe_feeds([RSS_SAMPLE, ATOM_SAMPLE], title="Unified", output_format="jsonfeed1.1")
    assert merged["source_count"] == 2
    assert merged["entry_count"] == 3
    assert merged["duplicates_removed"] == 1
    reparsed = mod.parse_feed(merged["output"])
    assert reparsed["entries"][0]["id"] == "post-103"


def test_rejects_xml_doctype_entity() -> None:
    evil = '<!DOCTYPE rss [<!ENTITY xxe "bad">]><rss><channel><title>&xxe;</title></channel></rss>'
    res = mod.handle_tool("parse_feed", {"content": evil})
    assert res["ok"] is False
    assert "DOCTYPE" in res["error"]


def test_error_handling_and_cli(capsys) -> None:
    assert mod.handle_tool("parse_feed", {"content": ""})["ok"] is False
    assert mod.handle_tool("convert_feed", {"content": RSS_SAMPLE, "target_format": "yaml"})["ok"] is False
    assert mod.handle_tool("merge_and_dedupe_feeds", {"feeds": []})["ok"] is False
    assert mod.handle_tool("unknown", {})["ok"] is False

    assert mod.main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert len(listed["tools"]) == 5

    args = json.dumps({"content": RSS_SAMPLE})
    assert mod.main(["--tool", "validate_feed", "--args", args]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["ok"] is True
    assert out["plugin_id"] == mod.PLUGIN_ID
    assert out["result"]["verdict"] == "valid"
