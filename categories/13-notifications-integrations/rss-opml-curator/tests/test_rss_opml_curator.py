"""Unit tests for rss-opml-curator."""

from __future__ import annotations

import json

import pytest

from src.rss_opml_curator import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_opml_hygiene,
    export_opml_and_markdown,
    handle_tool_call,
    main,
    merge_opml_lists,
    parse_opml_feeds,
)

OPML_A = """<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
  <head><title>List A</title></head>
  <body>
    <outline text="Engineering">
      <outline type="rss" text="Platform Status" xmlUrl="https://status.example.test/feed.rss" htmlUrl="https://status.example.test"/>
      <outline type="rss" text="" xmlUrl="http://api.example.com/legacy.xml"/>
    </outline>
  </body>
</opml>"""

OPML_B = """<?xml version="1.0" encoding="UTF-8"?>
<opml version="2.0">
  <head><title>List B</title></head>
  <body>
    <outline text="News">
      <outline type="rss" text="Platform Status" xmlUrl="https://status.example.test/feed.rss/"/>
      <outline type="rss" text="Docs Updates" xmlUrl="https://docs.example.com/atom.xml"/>
    </outline>
  </body>
</opml>"""


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-rss-opml-curator"
    assert [t["name"] for t in TOOL_SPEC] == [
        "parse_opml_feeds",
        "audit_opml_hygiene",
        "merge_opml_lists",
        "export_opml_and_markdown",
    ]


def test_parse_opml_feeds_extracts_folders() -> None:
    parsed = parse_opml_feeds(OPML_A)
    assert parsed["feed_count"] == 2
    assert parsed["folders"] == ["Engineering"]


def test_audit_opml_hygiene_flags_http_and_missing_title() -> None:
    res = audit_opml_hygiene(OPML_A)
    assert res["valid"] is True
    assert len(res["insecure_http"]) == 1
    assert len(res["missing_title"]) == 1


def test_merge_opml_lists_deduplicates() -> None:
    merged = merge_opml_lists([OPML_A, OPML_B], title="Unified Feeds")
    assert merged["input_feed_count"] == 4
    assert merged["merged_feed_count"] == 3
    assert merged["duplicates_removed"] == 1
    assert "<title>Unified Feeds</title>" in merged["opml_xml"]


def test_export_opml_and_markdown_roundtrip() -> None:
    feeds = parse_opml_feeds(OPML_B)["feeds"]
    out = export_opml_and_markdown(feeds, title="Team Directory")
    assert out["feed_count"] == 2
    assert "## News" in out["markdown"]
    assert parse_opml_feeds(out["opml_xml"])["feed_count"] == 2


def test_validation_errors() -> None:
    with pytest.raises(ValueError, match="Invalid OPML XML"):
        parse_opml_feeds("<not-closed")
    with pytest.raises(ValueError, match="<opml>"):
        parse_opml_feeds("<rss version='2.0'/>")


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    out = handle_tool_call("parse_opml_feeds", {"opml_xml": OPML_B})
    assert out["ok"] is True
    assert out["result"]["feed_count"] == 2

    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})

    rc = main(["--list-tools"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4


def test_invalid_scheme_fails_audit() -> None:
    bad = '<opml version="2.0"><body><outline text="Bad" xmlUrl="ftp://example.test/f.xml"/></body></opml>'
    res = audit_opml_hygiene(bad)
    assert res["valid"] is False
    assert len(res["invalid_scheme"]) == 1
