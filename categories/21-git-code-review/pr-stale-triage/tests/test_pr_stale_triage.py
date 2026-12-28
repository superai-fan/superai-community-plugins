"""Unit tests for pr-stale-triage."""

from __future__ import annotations

import json
import pytest

from src.pr_stale_triage import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    main,
    render_triage_board,
    route_pr_actions,
    score_pr_backlog,
    summarize_reviewer_load,
)


SAMPLE_PRS = [
    {
        "id": 101,
        "title": "feat: add caching layer",
        "author": "alice",
        "created_days_ago": 10,
        "last_activity_days_ago": 5,
        "reviewers": ["bob"],
        "review_status": "pending",
        "ci_status": "passing",
        "has_conflict": False,
        "labels": ["P1"],
        "additions": 320,
        "deletions": 80,
    },
    {
        "id": 102,
        "title": "fix: auth token edge case",
        "author": "carol",
        "created_days_ago": 20,
        "last_activity_days_ago": 4,
        "reviewers": ["bob", "dave"],
        "review_status": "pending",
        "ci_status": "passing",
        "has_conflict": True,
        "labels": ["security"],
        "additions": 50,
        "deletions": 10,
    },
    {
        "id": 103,
        "title": "chore: legacy experiment",
        "author": "erin",
        "created_days_ago": 45,
        "last_activity_days_ago": 35,
        "reviewers": [],
        "review_status": "unassigned",
        "ci_status": "unknown",
        "has_conflict": False,
        "labels": [],
    },
    {
        "id": 104,
        "title": "docs: release guide",
        "author": "frank",
        "created_days_ago": 2,
        "last_activity_days_ago": 1,
        "reviewers": ["dave"],
        "review_status": "approved",
        "approvals": 1,
        "required_approvals": 1,
        "ci_status": "passing",
        "has_conflict": False,
    },
    {
        "id": 105,
        "title": "wip: long running RFC",
        "author": "grace",
        "created_days_ago": 50,
        "last_activity_days_ago": 40,
        "reviewers": [],
        "draft": True,
        "ci_status": "passing",
        "labels": ["keep-open"],
    },
]


def test_score_pr_backlog_ranks_conflict_and_priority_high():
    res = score_pr_backlog(SAMPLE_PRS)
    assert res["total_prs"] == 5
    assert res["conflict_count"] == 1
    top_ids = [item["id"] for item in res["items"][:2]]
    assert 102 in top_ids
    pr_102 = next(x for x in res["items"] if x["id"] == 102)
    assert pr_102["priority_multiplier"] == 1.5
    assert pr_102["risk_band"] in {"high", "critical"}


def test_score_pr_backlog_supports_iso_dates():
    prs = [
        {
            "id": 7,
            "title": "refactor: parser",
            "author": "dev",
            "created_at": "2026-10-01T00:00:00Z",
            "updated_at": "2026-10-10T00:00:00Z",
            "review_status": "pending",
            "reviewers": ["rev1"],
        }
    ]
    res = score_pr_backlog(prs, reference_date="2026-10-15T00:00:00Z")
    item = res["items"][0]
    assert item["age_days"] == 14.0
    assert item["idle_days"] == 5.0


def test_route_pr_actions_assigns_expected_queues():
    res = route_pr_actions(SAMPLE_PRS)
    by_id = {item["id"]: item["action"] for item in res["items"]}
    assert by_id[101] == "ping_reviewer"
    assert by_id[102] == "rebase_author"
    assert by_id[103] == "close_candidate"
    assert by_id[104] == "ready_to_merge"
    assert by_id[105] == "active"


def test_route_pr_actions_flags_ci_failure_and_stale_warning():
    prs = [
        {
            "id": 201,
            "title": "fix: lint",
            "author": "a",
            "created_days_ago": 5,
            "last_activity_days_ago": 2,
            "ci_status": "failing",
            "review_status": "changes_requested",
        },
        {
            "id": 202,
            "title": "feat: stalled",
            "author": "b",
            "created_days_ago": 18,
            "last_activity_days_ago": 16,
            "ci_status": "passing",
            "review_status": "changes_requested",
        },
    ]
    res = route_pr_actions(prs)
    by_id = {item["id"]: item["action"] for item in res["items"]}
    assert by_id[201] == "fix_ci"
    assert by_id[202] == "stale_warning"


def test_summarize_reviewer_load_counts_pending_and_overdue():
    load = summarize_reviewer_load(SAMPLE_PRS)
    assert load["unassigned_count"] == 1
    assert load["unassigned_pr_ids"] == [103]
    bob = next(r for r in load["reviewers"] if r["reviewer"] == "bob")
    assert bob["pending_count"] == 2
    assert bob["overdue_count"] == 2
    assert bob["avg_wait_days"] == 4.5


def test_render_triage_board_markdown_output():
    board = render_triage_board(SAMPLE_PRS, title="Sprint 12 PR Triage", max_items_per_bucket=5)
    assert board["total_prs"] == 5
    md = board["markdown"]
    assert "# Sprint 12 PR Triage" in md
    assert "Request Rebase" in md
    assert "Reviewer Load" in md
    assert "#102" in md


def test_validation_and_policy_errors():
    with pytest.raises(ValueError, match="close_days"):
        score_pr_backlog(SAMPLE_PRS, policy={"stale_days": 20, "close_days": 10})
    with pytest.raises(ValueError, match="Invalid ISO date"):
        score_pr_backlog([], reference_date="not-a-date")
    with pytest.raises(ValueError, match="requires an 'id'"):
        score_pr_backlog([{"title": "missing id"}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nonexistent_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("route_pr_actions", {"prs": SAMPLE_PRS[:2]})
    assert res["total_prs"] == 2
    assert PLUGIN_ID == "superai-pr-stale-triage"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "score_pr_backlog",
        "route_pr_actions",
        "summarize_reviewer_load",
        "render_triage_board",
    }
