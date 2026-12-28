"""Unit tests for pr-review-assign."""

from __future__ import annotations

import json
import pytest

from src.pr_review_assign import (
    PLUGIN_ID,
    TOOL_SPEC,
    assign_pr_batch,
    assign_reviewers,
    check_reviewer_capacity,
    handle_tool_call,
    main,
    render_assignment_plan,
)


REVIEWERS = [
    {"name": "alice", "domains": ["auth", "security"], "open_reviews": 1, "max_reviews": 4},
    {"name": "bob", "domains": ["auth"], "open_reviews": 4, "max_reviews": 4},
    {"name": "carol", "domains": ["billing"], "open_reviews": 0, "max_reviews": 4},
    {"name": "dave", "domains": ["auth"], "open_reviews": 0, "max_reviews": 4, "ooo": True},
    {"name": "erin", "domains": ["api"], "open_reviews": 1, "max_reviews": 5},
]


def test_assign_reviewers_skips_author_ooo_and_prefers_capacity():
    pr = {"id": 10, "author": "alice", "paths": ["src/auth/jwt.py"]}
    res = assign_reviewers(pr, REVIEWERS, required_count=2, include_shadow=True)
    names = [a["name"] for a in res["assigned"]]
    assert "alice" not in names
    assert "dave" not in names
    assert res["excluded_ooo"] == ["dave"]
    # bob is at capacity, so carol and erin should be selected before bob.
    assert set(names) == {"carol", "erin"}


def test_assign_reviewers_prefers_matching_expert_with_capacity():
    pr = {"id": 11, "author": "erin", "paths": ["src/auth/session.py"]}
    res = assign_reviewers(pr, REVIEWERS, required_count=1, include_shadow=True)
    assert res["assigned"][0]["name"] == "alice"
    assert "auth" in res["assigned"][0]["matched_domains"]
    assert res["shadow_reviewer"] is not None
    assert res["shadow_reviewer"]["name"] == "carol"


def test_assign_pr_batch_updates_live_load():
    prs = [
        {"id": 1, "author": "dev1", "paths": ["src/auth/a.py"]},
        {"id": 2, "author": "dev2", "paths": ["src/billing/b.py"]},
    ]
    batch = assign_pr_batch(prs, REVIEWERS, required_count=1)
    assert batch["pr_count"] == 2
    assert batch["total_shortfall"] == 0
    alice = next(r for r in batch["final_load"] if r["name"] == "alice")
    carol = next(r for r in batch["final_load"] if r["name"] == "carol")
    assert alice["open_reviews"] == 2
    assert carol["open_reviews"] == 1


def test_check_reviewer_capacity_reports_counts():
    cap = check_reviewer_capacity(REVIEWERS)
    assert cap["reviewer_count"] == 5
    assert cap["ooo_count"] == 1
    assert cap["saturated_count"] == 1
    assert cap["active_available_count"] == 3
    assert cap["total_free_slots"] == 11


def test_render_assignment_plan_markdown():
    prs = [{"id": 1, "author": "dev1", "paths": ["src/auth/a.py"]}]
    rep = render_assignment_plan(prs, REVIEWERS, required_count=1, team_name="core")
    md = rep["markdown"]
    assert "# PR Reviewer Assignment Plan: core" in md
    assert "Resulting Reviewer Load" in md


def test_shortfall_reported_when_pool_too_small():
    res = assign_reviewers({"id": 9, "author": "alice"}, [{"name": "alice"}], required_count=2)
    assert res["assigned_count"] == 0
    assert res["shortfall"] == 2


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty 'name'"):
        check_reviewer_capacity([{"domains": ["auth"]}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("check_reviewer_capacity", {"reviewers": REVIEWERS})
    assert res["ooo_count"] == 1
    assert PLUGIN_ID == "superai-pr-review-assign"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "assign_reviewers",
        "assign_pr_batch",
        "check_reviewer_capacity",
        "render_assignment_plan",
    }
