"""Unit tests for git-branch-clean."""

from __future__ import annotations

import json
import pytest

from src.git_branch_clean import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_pruning_plan,
    classify_branches,
    handle_tool_call,
    main,
    render_cleanup_report,
    summarize_branch_owners,
)


SAMPLE_BRANCHES = [
    {"name": "main", "author": "release-bot", "days_since_commit": 1, "merged": False},
    {"name": "release/v2.0", "author": "alice", "days_since_commit": 120, "merged": False},
    {"name": "feat/done-login", "author": "alice", "days_since_commit": 20, "merged": True},
    {"name": "feat/fresh-merge", "author": "bob", "days_since_commit": 2, "merged": True},
    {"name": "feat/open-work", "author": "bob", "days_since_commit": 60, "merged": False, "has_open_pr": True, "ahead": 3},
    {"name": "exp/stale-ui", "author": "carol", "days_since_commit": 50, "merged": False, "ahead": 2},
    {"name": "exp/old-orphan", "author": "carol", "days_since_commit": 140, "merged": False, "ahead": 5},
    {"name": "fix/active-bug", "author": "dave", "days_since_commit": 5, "merged": False, "ahead": 1},
]


def test_classify_branches_covers_all_statuses():
    res = classify_branches(SAMPLE_BRANCHES)
    by_name = {b["name"]: b["status"] for b in res["items"]}
    assert by_name["main"] == "protected"
    assert by_name["release/v2.0"] == "protected"
    assert by_name["feat/done-login"] == "delete_merged"
    assert by_name["feat/fresh-merge"] == "keep_active"
    assert by_name["feat/open-work"] == "hold_open_pr"
    assert by_name["exp/stale-ui"] == "archive_stale"
    assert by_name["exp/old-orphan"] == "review_orphan"
    assert by_name["fix/active-bug"] == "keep_active"
    assert res["cleanup_candidate_count"] == 3


def test_classify_branches_supports_iso_timestamps():
    res = classify_branches(
        [{"name": "feat/iso", "last_commit_at": "2026-09-01T00:00:00Z", "merged": True}],
        reference_date="2026-09-16T00:00:00Z",
    )
    item = res["items"][0]
    assert item["age_days"] == 15.0
    assert item["status"] == "delete_merged"


def test_retention_prefix_protects_archive_branches():
    res = classify_branches(
        [{"name": "archive/2025-snapshot", "days_since_commit": 400, "merged": False, "ahead": 10}]
    )
    assert res["items"][0]["status"] == "protected"


def test_build_pruning_plan_creates_phased_batches():
    plan = build_pruning_plan(SAMPLE_BRANCHES, batch_size=1)
    assert plan["cleanup_candidate_count"] == 3
    p_map = {p["phase_id"]: p for p in plan["phases"]}
    assert p_map["phase_1_merged"]["batches"] == [["feat/done-login"]]
    assert p_map["phase_2_stale"]["batches"] == [["exp/stale-ui"]]
    assert p_map["phase_3_orphan"]["batches"] == [["exp/old-orphan"]]


def test_summarize_branch_owners_ranks_by_debt():
    owners = summarize_branch_owners(SAMPLE_BRANCHES)
    assert owners["owners"][0]["author"] == "carol"
    assert owners["owners"][0]["debt_count"] == 2
    assert owners["owners"][0]["review_orphan"] == 1


def test_render_cleanup_report_contains_advisory_commands():
    rep = render_cleanup_report(SAMPLE_BRANCHES, repo_name="core-service")
    md = rep["markdown"]
    assert "# Branch Cleanup Report: core-service" in md
    assert "git branch -d feat/done-login" in md
    assert "Phase 3" in md


def test_validation_errors():
    with pytest.raises(ValueError, match="orphan_days"):
        classify_branches(SAMPLE_BRANCHES, policy={"stale_days": 60, "orphan_days": 30})
    with pytest.raises(ValueError, match="non-empty 'name'"):
        classify_branches([{"merged": True}])
    with pytest.raises(ValueError, match="Invalid ISO timestamp"):
        classify_branches([], reference_date="bad-date")
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("unknown_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("build_pruning_plan", {"branches": SAMPLE_BRANCHES})
    assert res["total_branches"] == 8
    assert PLUGIN_ID == "superai-git-branch-clean"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "classify_branches",
        "build_pruning_plan",
        "summarize_branch_owners",
        "render_cleanup_report",
    }
