"""Unit tests for doc-changelog-qa plugin."""

from __future__ import annotations

import json

import pytest

from src.doc_changelog_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_changelog,
    check_compare_links,
    check_version_ordering,
    handle_tool_call,
    main,
    render_changelog_qa_markdown,
)

GOOD_CL = """# Changelog

## [Unreleased]

### Added
- Draft feature.

## [1.1.0] - 2026-12-15

### Fixed
- Bug fix.

## [1.0.0] - 2026-12-01

### Added
- Initial release.

[Unreleased]: https://repo.example.com/compare/v1.1.0...HEAD
[1.1.0]: https://repo.example.com/compare/v1.0.0...v1.1.0
[1.0.0]: https://repo.example.com/releases/tag/v1.0.0
"""

BAD_CL = """# Changelog

## [1.0.0] - 2026-12-01
### Misc
- Stuff.

## [1.2.0] - 2026-12-20
### Added

## [bad] - 2026-99-99

[orphan]: https://repo.example.com/x
[1.0.0]: https://repo.example.com/a
[1.0.0]: https://repo.example.com/b
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-doc-changelog-qa"
    assert {t["name"] for t in TOOL_SPEC} == {
        "audit_changelog",
        "check_version_ordering",
        "check_compare_links",
        "render_changelog_qa_markdown",
    }


def test_audit_good_changelog() -> None:
    res = audit_changelog(GOOD_CL)
    assert res["valid"] is True
    assert res["score"] == 100.0
    assert res["error_count"] == 0


def test_audit_bad_changelog_catches_issues() -> None:
    res = audit_changelog(BAD_CL)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert {
        "version_order",
        "invalid_semver",
        "invalid_date",
        "missing_unreleased",
        "invalid_category",
        "empty_category",
        "orphan_compare_link",
        "duplicate_compare_link",
    }.issubset(codes)


def test_check_version_ordering() -> None:
    ok = check_version_ordering(GOOD_CL)
    assert ok["valid"] is True
    assert ok["release_count"] == 2


def test_check_compare_links() -> None:
    ok = check_compare_links(GOOD_CL)
    assert ok["valid"] is True
    assert ok["missing_links"] == []
    assert ok["orphan_links"] == []


def test_render_changelog_qa_markdown() -> None:
    rep = render_changelog_qa_markdown(BAD_CL, title="Release Gate")
    assert rep["valid"] is False
    assert "# Release Gate" in rep["markdown"]
    assert "FAIL" in rep["markdown"]


def test_invalid_input_raises() -> None:
    with pytest.raises(ValueError, match="must be a string"):
        audit_changelog(123)  # type: ignore[arg-type]


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("check_version_ordering", {"markdown": GOOD_CL})
    assert res["valid"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
