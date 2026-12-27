"""Unit tests for changelog-md-merge plugin."""

from __future__ import annotations

import json

import pytest

from src.changelog_md_merge import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    lint_changelog,
    main,
    merge_package_changelogs,
    parse_changelog,
    render_release_portal_html,
)

CORE_LOG = """# Changelog
## [Unreleased]
### Added
- Streaming parser preview.

## [1.2.0] - 2026-12-20
### Added
- New export filter.
### Fixed
- Crash on empty payload.

## [1.1.0] - 2026-11-10
### Security
- Hardened escaping rules.
"""

UI_LOG = """## [1.2.0] - 2026-12-22
### Added
- New export filter.
- Compact table density toggle.
"""


def test_plugin_id_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-changelog-md-merge"
    assert {t["name"] for t in TOOL_SPEC} == {
        "parse_changelog",
        "lint_changelog",
        "merge_package_changelogs",
        "render_release_portal_html",
    }


def test_parse_changelog_structure() -> None:
    parsed = parse_changelog(CORE_LOG)
    assert parsed["release_count"] == 3
    assert parsed["entry_count"] == 4
    assert parsed["releases"][1]["version"] == "1.2.0"
    assert "Added" in parsed["releases"][1]["categories"]


def test_lint_changelog_valid() -> None:
    res = lint_changelog(CORE_LOG)
    assert res["valid"] is True
    assert res["issue_count"] == 0


def test_lint_changelog_detects_bad_order_and_semver() -> None:
    bad = "## [1.0.0] - 2026-01-01\n### Misc\n- Item\n## [2.0.0] - 2026-02-01\n### Added\n- Newer\n## [badver] - 2026/03/01"
    res = lint_changelog(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "VERSION_ORDER" in codes
    assert "DATE_ORDER" in codes
    assert "INVALID_SEMVER" in codes
    assert "INVALID_DATE" in codes
    assert "NON_STANDARD_CATEGORY" in codes


def test_merge_package_changelogs_dedup_and_order() -> None:
    merged = merge_package_changelogs(
        [{"package": "core", "markdown": CORE_LOG}, {"package": "ui", "markdown": UI_LOG}],
        title="Monorepo Changelog",
    )
    assert merged["deduplicated_count"] == 1
    assert merged["releases"][0]["version"] == "Unreleased"
    assert merged["releases"][1]["version"] == "1.2.0"
    assert merged["releases"][1]["date"] == "2026-12-22"
    assert "**[ui]** Compact table density toggle." in merged["markdown"]


def test_render_release_portal_html_zero_cdn_and_escaped() -> None:
    md = "## [2.0.0] - 2026-12-26\n### Added\n- Safe <script> tag handling."
    out = render_release_portal_html(md, title="Product <Releases>")
    doc = out["html"]
    assert "<!DOCTYPE html>" in doc
    assert "https://" not in doc
    assert "<script>" not in doc
    assert "&lt;script&gt;" in doc
    assert "Product &lt;Releases&gt;" in doc


def test_merge_empty_packages_raises() -> None:
    with pytest.raises(ValueError, match="non-empty list"):
        merge_package_changelogs([])


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    listed = json.loads(capsys.readouterr().out)
    assert listed["plugin_id"] == PLUGIN_ID
    out = handle_tool_call("lint_changelog", {"markdown": CORE_LOG})
    assert out["valid"] is True
