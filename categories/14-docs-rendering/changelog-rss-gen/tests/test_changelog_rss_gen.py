"""Unit tests for changelog-rss-gen plugin."""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET

import pytest

from src.changelog_rss_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    parse_changelog_releases,
    render_atom_feed,
    render_json_feed,
    summarize_changelog_stats,
)

SAMPLE_CHANGELOG = """# Changelog
## [Unreleased]
### Added
- Draft feature.

## [2.1.0] - 2026-12-20
### Added
- Export <XML> feed.
### Fixed
- Timezone parsing bug.

## [2.0.0] - 2026-11-01
### Security
- Stricter input validation.
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-changelog-rss-gen"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_changelog_releases",
        "render_atom_feed",
        "render_json_feed",
        "summarize_changelog_stats",
    }


def test_parse_changelog_releases_skips_unreleased() -> None:
    res = parse_changelog_releases(SAMPLE_CHANGELOG, include_unreleased=False)
    assert res["release_count"] == 2
    assert res["releases"][0]["version"] == "2.1.0"

    with_unrel = parse_changelog_releases(SAMPLE_CHANGELOG, include_unreleased=True)
    assert with_unrel["release_count"] == 3


def test_render_atom_feed_valid_xml() -> None:
    out = render_atom_feed(SAMPLE_CHANGELOG, feed_title="Acme API")
    assert out["content_type"] == "application/atom+xml"
    assert out["entry_count"] == 2
    root = ET.fromstring(out["xml"])
    assert root.tag.endswith("feed")
    assert "https://releases.example.com/releases/2.1.0" in out["xml"]
    contents = [el.text or "" for el in root.iter() if el.tag.endswith("content")]
    assert contents and "&lt;XML&gt;" in contents[0]


def test_render_json_feed_v1_1() -> None:
    out = render_json_feed(SAMPLE_CHANGELOG, feed_title="Acme API", max_entries=1)
    assert out["entry_count"] == 1
    feed = out["feed"]
    assert feed["version"] == "https://jsonfeed.org/version/1.1"
    assert feed["items"][0]["date_published"] == "2026-12-20T00:00:00Z"
    assert feed["items"][0]["tags"] == ["Added", "Fixed"]


def test_summarize_changelog_stats() -> None:
    stats = summarize_changelog_stats(SAMPLE_CHANGELOG)
    assert stats["release_count"] == 3
    assert stats["total_entries"] == 4
    assert stats["category_totals"]["Added"] == 2


def test_invalid_max_entries_raises() -> None:
    with pytest.raises(ValueError, match="must be positive"):
        render_atom_feed(SAMPLE_CHANGELOG, max_entries=0)


def test_safe_fallback_url() -> None:
    out = render_json_feed(SAMPLE_CHANGELOG, home_url="javascript:alert(1)")
    assert out["feed"]["home_page_url"] == "https://releases.example.com"


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("summarize_changelog_stats", {"markdown": SAMPLE_CHANGELOG})
    assert out["total_entries"] == 4
