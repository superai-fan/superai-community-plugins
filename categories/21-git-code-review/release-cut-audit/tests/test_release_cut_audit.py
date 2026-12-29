"""Unit tests for release_cut_audit."""

from __future__ import annotations

import json
import pytest

from src.release_cut_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_changelog_entry,
    check_version_sync,
    evaluate_release_gate,
    handle_tool_call,
    main,
    scan_stale_markers,
)

CLEAN_FILES = {
    "pyproject.toml": '[project]\nname = "demo"\nversion = "1.4.0"\n',
    "package.json": '{"name": "demo", "version": "1.4.0"}',
    "superai-plugin.json": '{"id": "superai-demo", "version": "1.4.0"}',
    "src/__init__.py": '__version__ = "1.4.0"\n',
    "CHANGELOG.md": "## [1.4.0] - 2026-12-26\n\n- Added caching layer.\n",
    "README.md": "# Demo v1.4.0\n",
}


def test_check_version_sync_all_aligned() -> None:
    res = check_version_sync(CLEAN_FILES, expected_version="1.4.0")
    assert res["in_sync"] is True
    assert res["mismatch_count"] == 0
    assert res["missing_version_files"] == []


def test_check_version_sync_detects_drift() -> None:
    drifted = {**CLEAN_FILES, "package.json": '{"version": "1.3.9"}'}
    res = check_version_sync(drifted, expected_version="1.4.0")
    assert res["in_sync"] is False
    assert res["mismatch_count"] == 1
    assert res["mismatches"][0]["path"] == "package.json"
    assert res["mismatches"][0]["found"] == "1.3.9"


def test_scan_stale_markers_counts_and_blocking() -> None:
    files = {
        "a.py": "# TODO: polish docs\n# FIXME: retry edge\n# BLOCKER: fix leak\n",
    }
    res = scan_stale_markers(files, fail_on_markers=["BLOCKER", "FIXME"])
    assert res["total_markers"] == 3
    assert res["blocking_markers"] == 2
    assert res["tag_counts"]["TODO"] == 1


def test_audit_changelog_entry_ready_and_missing() -> None:
    ok = audit_changelog_entry(CLEAN_FILES["CHANGELOG.md"], "1.4.0")
    assert ok["ready"] is True
    assert ok["release_date"] == "2026-12-26"

    missing = audit_changelog_entry(CLEAN_FILES["CHANGELOG.md"], "2.0.0")
    assert missing["ready"] is False
    assert missing["found"] is False

    empty = audit_changelog_entry("## [2.0.0]\n\n## [1.4.0] - 2026-12-26\n- x\n", "2.0.0")
    assert empty["ready"] is False
    assert len(empty["issues"]) == 2


def test_evaluate_release_gate_go_and_no_go() -> None:
    go = evaluate_release_gate(CLEAN_FILES, target_version="1.4.0")
    assert go["decision"] == "go"
    assert go["go"] is True
    assert "GO" in go["markdown"]

    dirty = {
        **CLEAN_FILES,
        "package.json": '{"version": "1.3.0"}',
        "src/mod.py": "# BLOCKER: unresolved issue\n",
    }
    nogo = evaluate_release_gate(dirty, target_version="1.4.0")
    assert nogo["decision"] == "no-go"
    assert nogo["go"] is False
    assert len(nogo["blockers"]) == 2


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        check_version_sync({})
    with pytest.raises(ValueError):
        audit_changelog_entry("## 1.0.0", "   ")
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_check_version_sync_infers_majority_version() -> None:
    files = {
        "a.json": '{"version": "2.1.0"}',
        "b.json": '{"version": "2.1.0"}',
        "c.json": '{"version": "2.0.0"}',
    }
    res = check_version_sync(files)
    assert res["expected_version"] == "2.1.0"
    assert res["mismatch_count"] == 1


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-release-cut-audit"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("check_version_sync", {"files": CLEAN_FILES, "expected_version": "1.4.0"})
    assert out["in_sync"] is True

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
