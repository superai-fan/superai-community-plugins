"""Unit tests for changelog_unrel_qa."""

from __future__ import annotations

import json
import pytest

from src.changelog_unrel_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_changelog_drift,
    draft_missing_entries,
    handle_tool_call,
    main,
    parse_unreleased_section,
    render_drift_report,
)

CHANGELOG = """# Changelog

## [Unreleased]

### Added
- Added export command (#101)

### Fixed
- Fixed empty state crash (#999)

## [1.0.0] - 2026-12-01
- Initial release (#1)
"""

MERGED_PRS = [
    {"number": 101, "title": "feat: add export command"},
    {"number": 102, "title": "fix: handle null payload"},
    {"number": 103, "title": "feat(auth): enforce token check", "labels": ["security"]},
    {"number": 104, "title": "chore: bump dev linter"},
]


def test_parse_unreleased_section() -> None:
    res = parse_unreleased_section(CHANGELOG)
    assert res["found"] is True
    assert res["entry_count"] == 2
    assert res["referenced_ids"] == ["#101", "#999"]
    assert "Added" in res["sections"]


def test_parse_missing_unreleased_section() -> None:
    res = parse_unreleased_section("# Changelog\n\n## [1.0.0]\n- Init\n")
    assert res["found"] is False
    assert res["entry_count"] == 0


def test_audit_changelog_drift_finds_missing_and_stray() -> None:
    res = audit_changelog_drift(CHANGELOG, MERGED_PRS)
    assert res["in_sync"] is False
    assert res["matched_count"] == 1
    assert res["missing_count"] == 2
    assert res["ignored_internal_count"] == 1
    assert res["stray_references"] == ["#999"]


def test_draft_missing_entries_groups_by_section() -> None:
    res = draft_missing_entries(CHANGELOG, MERGED_PRS)
    assert res["missing_count"] == 2
    assert "Fixed" in res["grouped"]
    assert "Security" in res["grouped"]
    assert "### Fixed" in res["markdown_patch"]
    assert "#102" in res["markdown_patch"]
    assert "#103" in res["markdown_patch"]


def test_render_drift_report_synced() -> None:
    synced_log = "## [Unreleased]\n\n### Added\n- Export command (#101)\n"
    res = render_drift_report(synced_log, [{"number": 101, "title": "feat: export command"}])
    assert res["drift"]["in_sync"] is True
    assert "SYNCED" in res["markdown"]


def test_render_drift_report_drifted() -> None:
    res = render_drift_report(CHANGELOG, MERGED_PRS)
    assert "DRIFT_DETECTED" in res["markdown"]
    assert "Suggested Additions" in res["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        parse_unreleased_section(123)  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        audit_changelog_drift(CHANGELOG, "not-a-list")  # type: ignore[arg-type]
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-changelog-unrel-qa"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("audit_changelog_drift", {"changelog": CHANGELOG, "merged_prs": MERGED_PRS})
    assert out["missing_count"] == 2

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
