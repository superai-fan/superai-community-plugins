"""Unit tests for git-release-note."""

from __future__ import annotations

import json
import pytest

from src.git_release_note import (
    PLUGIN_ID,
    TOOL_SPEC,
    categorize_merged_prs,
    extract_contributors,
    handle_tool_call,
    main,
    render_release_notes,
    suggest_release_bump,
)


SAMPLE_PRS = [
    {"number": 10, "title": "feat(api)!: drop legacy v1 endpoint", "author": "alice", "labels": ["breaking-change"]},
    {"number": 11, "title": "feat(cli): add json export", "author": "bob", "labels": ["highlight"]},
    {"number": 12, "title": "fix(parser): handle empty input", "author": "alice", "labels": []},
    {"number": 13, "title": "patch header sanitization", "author": "carol", "labels": ["security"]},
    {"number": 14, "title": "perf: reduce allocations", "author": "bob", "labels": []},
    {"number": 15, "title": "docs: add quickstart", "author": "dave", "labels": []},
    {"number": 16, "title": "chore: bump test fixture", "author": "bot", "labels": ["skip-changelog"]},
]


def test_categorize_merged_prs_buckets_and_skips():
    res = categorize_merged_prs(SAMPLE_PRS)
    assert res["total_input_prs"] == 7
    assert res["included_count"] == 6
    assert res["skipped_count"] == 1
    counts = res["counts_by_category"]
    assert counts["breaking"] == 1
    assert counts["features"] == 1
    assert counts["fixes"] == 1
    assert counts["security"] == 1
    assert counts["performance"] == 1
    assert counts["docs"] == 1


def test_extract_contributors_marks_first_time():
    res = extract_contributors(SAMPLE_PRS[:6], previous_contributors=["alice", "bob"])
    assert res["contributor_count"] == 4
    assert res["first_time_count"] == 2
    assert set(res["first_time_contributors"]) == {"carol", "dave"}


def test_suggest_release_bump_major_minor_patch():
    assert suggest_release_bump(SAMPLE_PRS, "v1.2.3")["next_version"] == "v2.0.0"
    assert suggest_release_bump([SAMPLE_PRS[1]], "v1.2.3")["next_version"] == "v1.3.0"
    assert suggest_release_bump([SAMPLE_PRS[2]], "1.2.3")["next_version"] == "1.2.4"
    assert suggest_release_bump([], "1.2.3")["recommended_bump"] == "none"


def test_render_release_notes_bilingual():
    rep = render_release_notes(
        SAMPLE_PRS,
        version="v2.0.0",
        release_date="2026-12-26",
        previous_contributors=["alice"],
    )
    md = rep["markdown"]
    assert "# Release v2.0.0 (2026-12-26)" in md
    assert "[BREAKING]" in md
    assert "Breaking Changes / 破坏性变更" in md
    assert "@carol (1) *(first-time)*" in md


def test_render_release_notes_english_only():
    rep = render_release_notes([SAMPLE_PRS[1]], version="v1.1.0", language="en")
    assert "New Features" in rep["markdown"]
    assert "新功能" not in rep["markdown"]


def test_validation_errors():
    with pytest.raises(ValueError, match="requires 'number' or 'id'"):
        categorize_merged_prs([{"title": "missing num"}])
    with pytest.raises(ValueError, match="non-empty"):
        render_release_notes(SAMPLE_PRS, version="")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("suggest_release_bump", {"prs": SAMPLE_PRS[:2], "current_version": "1.0.0"})
    assert res["recommended_bump"] == "major"
    assert PLUGIN_ID == "superai-git-release-note"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "categorize_merged_prs",
        "extract_contributors",
        "suggest_release_bump",
        "render_release_notes",
    }


def test_empty_prs_yields_minimal_notes():
    rep = render_release_notes([], version="v0.1.0")
    assert rep["included_count"] == 0
    assert "# Release v0.1.0" in rep["markdown"]
