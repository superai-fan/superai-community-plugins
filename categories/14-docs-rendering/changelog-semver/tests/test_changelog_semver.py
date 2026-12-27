"""Unit tests for changelog-semver plugin."""

from __future__ import annotations

import json

import pytest

from src.changelog_semver import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    list_release_history,
    main,
    promote_unreleased,
    recommend_next_version,
    validate_unreleased,
)

CHANGELOG = """# Changelog

## [Unreleased]

### Added
- Support dark mode export.

### Fixed
- Resolve date rounding issue.

## [1.2.0] - 2026-12-01

### Added
- Initial SVG renderer.

[Unreleased]: https://repo.example.com/project/compare/v1.2.0...HEAD
[1.2.0]: https://repo.example.com/project/releases/tag/v1.2.0
"""


def test_plugin_id_and_spec() -> None:
    assert PLUGIN_ID == "superai-changelog-semver"
    assert {t["name"] for t in TOOL_SPEC} == {
        "validate_unreleased",
        "recommend_next_version",
        "promote_unreleased",
        "list_release_history",
    }


def test_validate_unreleased_clean_and_errors() -> None:
    ok = validate_unreleased(CHANGELOG)
    assert ok["valid"] is True
    assert ok["entry_count"] == 2

    empty = "# Changelog\n## [Unreleased]\n\n## [1.0.0] - 2026-11-01\n### Added\n- Init\n"
    bad = validate_unreleased(empty)
    assert bad["valid"] is False
    assert bad["issues"][0]["code"] == "empty_unreleased"


def test_recommend_next_version_bumps() -> None:
    minor = recommend_next_version(CHANGELOG)
    assert minor["recommended_bump"] == "minor"
    assert minor["recommended_version"] == "1.3.0"

    breaking = "# Changelog\n## [Unreleased]\n### Removed\n- Drop legacy endpoint.\n## [1.2.0] - 2026-12-01\n"
    major = recommend_next_version(breaking)
    assert major["recommended_bump"] == "major"
    assert major["recommended_version"] == "2.0.0"

    patch_md = "# Changelog\n## [Unreleased]\n### Fixed\n- Fix typo.\n## [1.2.0] - 2026-12-01\n"
    patch = recommend_next_version(patch_md)
    assert patch["recommended_bump"] == "patch"
    assert patch["recommended_version"] == "1.2.1"


def test_promote_unreleased_updates_links() -> None:
    out = promote_unreleased(
        CHANGELOG,
        version="1.3.0",
        release_date="2026-12-26",
        repo_url="https://repo.example.com/project",
    )
    assert out["promoted_version"] == "1.3.0"
    assert out["previous_version"] == "1.2.0"
    assert "## [Unreleased]\n\n## [1.3.0] - 2026-12-26" in out["markdown"]
    assert "[Unreleased]: https://repo.example.com/project/compare/v1.3.0...HEAD" in out["markdown"]
    assert "[1.3.0]: https://repo.example.com/project/compare/v1.2.0...v1.3.0" in out["markdown"]


def test_list_release_history() -> None:
    hist = list_release_history(CHANGELOG)
    assert hist["release_count"] == 1
    assert hist["releases"][0]["version"] == "1.2.0"
    assert hist["releases"][0]["entry_count"] == 1


def test_invalid_inputs_raise() -> None:
    with pytest.raises(ValueError, match="Invalid SemVer"):
        promote_unreleased(CHANGELOG, version="abc", release_date="2026-12-26")
    with pytest.raises(ValueError, match="YYYY-MM-DD"):
        promote_unreleased(CHANGELOG, version="1.3.0", release_date="bad")


def test_nonstandard_category_warns() -> None:
    md = "# Changelog\n## [Unreleased]\n### Misc\n- Internal tweak.\n"
    res = validate_unreleased(md)
    assert res["valid"] is True
    assert res["warning_count"] == 1


def test_dispatch_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    res = handle_tool_call("list_release_history", {"markdown": CHANGELOG})
    assert res["release_count"] == 1
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    assert main(["--list-tools"]) == 0
    assert len(json.loads(capsys.readouterr().out)) == 4
