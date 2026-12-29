"""Tests for rss-page-monitor plugin."""

from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import rss_page_monitor as mod  # noqa: E402

RSS_XML = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0">
  <channel>
    <title>Example Tech</title>
    <link>https://example.com</link>
    <description>Updates</description>
    <item>
      <title>Python 3.12 Release</title>
      <link>https://example.com/py312?utm_source=feed&amp;id=1</link>
      <guid>post-1</guid>
      <description>&lt;p&gt;Faster &lt;b&gt;interpreter&lt;/b&gt;.&lt;/p&gt;</description>
      <category>python</category>
    </item>
    <item>
      <title>Python 3.12 Release</title>
      <link>https://example.com/py312?id=1</link>
      <guid>post-1-dup</guid>
      <description>Duplicate link entry</description>
    </item>
    <item>
      <title>Sponsored Gadget Deal</title>
      <link>https://example.com/deal</link>
      <guid>post-2</guid>
      <description>Buy now</description>
    </item>
  </channel>
</rss>"""

ATOM_XML = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <title>Atom Feed</title>
  <subtitle>Daily notes</subtitle>
  <link href="https://example.org/"/>
  <entry>
    <id>tag:example.org,2026:1</id>
    <title>Zero Trust Guide</title>
    <link rel="alternate" href="https://example.org/zero-trust"/>
    <summary>Security best practices</summary>
    <author><name>Grace</name></author>
    <category term="security"/>
  </entry>
</feed>"""


def test_parse_rss2_and_dedup_filter() -> None:
    parsed = mod.handle_tool("parse_feed", {"xml": RSS_XML})
    assert parsed["ok"] is True
    assert parsed["result"]["format"] == "rss2"
    assert parsed["result"]["entry_count"] == 3
    assert parsed["result"]["entries"][0]["summary"] == "Faster interpreter."

    filtered = mod.handle_tool(
        "filter_and_dedup_entries",
        {
            "entries": parsed["result"]["entries"],
            "include_keywords": ["python"],
            "exclude_keywords": ["sponsored"],
        },
    )
    assert filtered["ok"] is True
    assert filtered["result"]["kept_count"] == 1
    assert filtered["result"]["deduped_count"] == 1
    assert filtered["result"]["filtered_out_count"] == 1


def test_parse_atom_feed() -> None:
    res = mod.handle_tool("parse_feed", {"xml": ATOM_XML})
    assert res["ok"] is True
    assert res["result"]["format"] == "atom"
    entry = res["result"]["entries"][0]
    assert entry["author"] == "Grace"
    assert entry["link"] == "https://example.org/zero-trust"
    assert entry["categories"] == ["security"]


def test_reject_unsafe_xml_entity() -> None:
    bad_xml = '<!DOCTYPE rss [<!ENTITY xxe "bad">]><rss><channel/></rss>'
    res = mod.handle_tool("parse_feed", {"xml": bad_xml})
    assert res["ok"] is False
    assert "ENTITY" in res["error"]


def test_diff_page_content_ignores_scripts() -> None:
    prev = "<html><body><h1>Status</h1><p>All good</p><script>var t=1;</script></body></html>"
    same = "<html><body><h1>Status</h1><p>All good</p><script>var t=2;</script></body></html>"
    updated = "<html><body><h1>Status</h1><p>Maintenance window</p></body></html>"

    r1 = mod.handle_tool("diff_page_content", {"previous": prev, "current": same, "is_html": True})
    assert r1["ok"] is True and r1["result"]["changed"] is False
    assert r1["result"]["change_ratio"] == 0.0

    r2 = mod.handle_tool("diff_page_content", {"previous": prev, "current": updated, "is_html": True})
    assert r2["ok"] is True and r2["result"]["changed"] is True
    assert r2["result"]["added_lines"] == 1
    assert r2["result"]["removed_lines"] == 1
    assert "+Maintenance window" in r2["result"]["unified_diff"]


def test_page_monitor_pluggable_callback() -> None:
    pages = ["<p>Alpha</p>", "<p>Alpha</p>", "<p>Beta</p>"]
    it = iter(pages)
    monitor = mod.PageMonitor(fetcher=lambda _url: next(it))
    first = monitor.check_page("https://example.com/status")
    second = monitor.check_page("https://example.com/status")
    third = monitor.check_page("https://example.com/status")
    assert first["changed"] is True
    assert second["changed"] is False
    assert third["changed"] is True


def test_seen_ids_and_max_entries() -> None:
    entries = [
        {"id": "a", "title": "One", "link": "https://example.com/1"},
        {"id": "b", "title": "Two", "link": "https://example.com/2"},
        {"id": "c", "title": "Three", "link": "https://example.com/3"},
    ]
    res = mod.handle_tool("filter_and_dedup_entries", {"entries": entries, "seen_ids": ["a"], "max_entries": 1})
    assert res["ok"] is True
    assert [e["id"] for e in res["result"]["entries"]] == ["b"]
    assert res["result"]["deduped_count"] == 1


def test_cli_main_and_errors(capsys) -> None:
    assert mod.handle_tool("unknown", {})["ok"] is False
    assert mod.handle_tool("parse_feed", {"xml": 42})["ok"] is False
    assert mod.main(["--list-tools"]) == 0
    tools = json.loads(capsys.readouterr().out)
    assert tools["plugin_id"] == mod.PLUGIN_ID

    rc = mod.main(["--tool", "compute_content_hash", "--args", json.dumps({"content": "<p>Hi</p>", "is_html": True})])
    assert rc == 0
    out = json.loads(capsys.readouterr().out)
    assert len(out["result"]["sha256"]) == 64


def test_manifest_valid() -> None:
    manifest = json.loads((Path(__file__).resolve().parents[1] / "superai-plugin.json").read_text(encoding="utf-8"))
    assert manifest["id"] == mod.PLUGIN_ID
    assert manifest["category"] == "浏览器与网页"
    assert manifest["execution_mode"] == "hybrid"
