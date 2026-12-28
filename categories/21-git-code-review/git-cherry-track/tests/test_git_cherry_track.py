"""Unit tests for git-cherry-track."""

from __future__ import annotations

import json
import pytest

from src.git_cherry_track import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_backport_parity,
    handle_tool_call,
    list_pending_cherry_picks,
    main,
    render_backport_report,
    track_backports,
)


MAIN_COMMITS = [
    {"sha": "aaa111222333", "title": "fix: guard null header (#10)", "patch_id": "pid-1", "labels": ["backport"]},
    {"sha": "bbb222333444", "title": "sec: sanitize query param", "patch_id": "pid-2", "labels": ["security"]},
    {"sha": "ccc333444555", "title": "fix: timeout retry bug", "patch_id": "pid-3", "backport_to": ["release/v1.2"]},
    {"sha": "ddd444555666", "title": "feat: add new chart", "patch_id": "pid-4", "labels": []},
]

RELEASE_BRANCHES = {
    "release/v1.2": [
        {"sha": "r120001", "title": "fix: guard null header", "patch_id": "pid-1"},
        {"sha": "r120002", "title": "sec: sanitize query param", "patch_id": "pid-2-edited", "cherry_of": "bbb222333444"},
    ],
    "release/v1.1": [
        {"sha": "r110001", "title": "fix: guard null header (#10)", "patch_id": "pid-1"},
    ],
}


def test_track_backports_detects_applied_diverged_missing_and_not_targeted():
    res = track_backports(MAIN_COMMITS, RELEASE_BRANCHES)
    assert res["tracked_commit_count"] == 3
    by_sha = {row["sha"]: row["branches"] for row in res["matrix"]}
    assert by_sha["aaa1112223"]["release/v1.2"]["status"] == "applied"
    assert by_sha["bbb2223334"]["release/v1.2"]["status"] == "diverged"
    assert by_sha["ccc3334445"]["release/v1.2"]["status"] == "missing"
    assert by_sha["ccc3334445"]["release/v1.1"]["status"] == "not_targeted"


def test_list_pending_cherry_picks_builds_commands():
    pending = list_pending_cherry_picks(MAIN_COMMITS, RELEASE_BRANCHES)
    assert pending["pending_total"] == 2
    r12_cmds = [item["command"] for item in pending["queues"]["release/v1.2"]]
    assert any("ccc3334445" in cmd for cmd in r12_cmds)


def test_audit_backport_parity_scores_branches():
    parity = audit_backport_parity(MAIN_COMMITS, RELEASE_BRANCHES)
    assert parity["passed"] is False
    assert parity["branches"]["release/v1.2"]["diverged"] == 1
    assert parity["branches"]["release/v1.1"]["parity_pct"] == 50.0


def test_only_labeled_ignores_unlabeled_hotfix():
    commits = [{"sha": "fff000", "title": "fix: minor tweak", "patch_id": "pid-9", "labels": []}]
    res = track_backports(commits, {"release/v1.2": []}, only_labeled=True)
    assert res["tracked_commit_count"] == 0


def test_render_backport_report_markdown():
    rep = render_backport_report(MAIN_COMMITS, RELEASE_BRANCHES, repo_name="core-svc")
    md = rep["markdown"]
    assert "# Backport & Cherry-Pick Report: core-svc" in md
    assert "ACTION_REQUIRED" in md
    assert "git cherry-pick -x" in md


def test_clean_backports_pass():
    res = audit_backport_parity(
        [{"sha": "a1", "title": "fix: ok", "patch_id": "p1", "labels": ["backport"]}],
        {"release/v1.0": [{"sha": "b1", "title": "fix: ok", "patch_id": "p1"}]},
    )
    assert res["passed"] is True
    assert res["branches"]["release/v1.0"]["parity_pct"] == 100.0


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty 'sha'"):
        track_backports([{"title": "missing sha"}], {})
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("audit_backport_parity", {"main_commits": MAIN_COMMITS, "release_branches": RELEASE_BRANCHES})
    assert res["tracked_commit_count"] == 3
    assert PLUGIN_ID == "superai-git-cherry-track"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "track_backports",
        "list_pending_cherry_picks",
        "audit_backport_parity",
        "render_backport_report",
    }
