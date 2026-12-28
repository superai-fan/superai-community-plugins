"""Unit tests for git_commit_stats."""

from __future__ import annotations

import json
import pytest

from src.git_commit_stats import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_author_concentration,
    compute_commit_velocity,
    handle_tool_call,
    main,
    render_velocity_report,
    summarize_pr_trends,
)

COMMITS = [
    {"author": "alice", "timestamp": "2026-12-01T10:00:00Z", "lines_changed": 40},
    {"author": "alice", "timestamp": "2026-12-01T22:00:00Z", "lines_changed": 25},
    {"author": "alice", "timestamp": "2026-12-05T14:00:00Z", "lines_changed": 15},
    {"author": "bob", "timestamp": "2026-12-08T11:00:00Z", "lines_changed": 30},
]

PRS = [
    {"lines_changed": 50, "review_turns": 1},
    {"lines_changed": 60, "review_turns": 2},
    {"lines_changed": 180, "review_turns": 3},
    {"lines_changed": 220, "review_turns": 4},
]


def test_compute_commit_velocity_weeks_and_after_hours() -> None:
    res = compute_commit_velocity(COMMITS)
    assert res["total_commits"] == 4
    assert res["week_count"] == 2
    assert res["avg_commits_per_week"] == 2.0
    assert res["peak_weekday"] == "Tue"
    assert res["after_hours_share_pct"] == 50.0
    assert res["weekend_share_pct"] == 25.0


def test_analyze_author_concentration() -> None:
    res = analyze_author_concentration(COMMITS)
    assert res["author_count"] == 2
    assert res["top1_share_pct"] == 75.0
    assert res["concentration_risk"] == "high"


def test_summarize_pr_trends_growing() -> None:
    res = summarize_pr_trends(PRS)
    assert res["pr_count"] == 4
    assert res["size_trend"] == "growing"
    assert res["review_turns"]["mean"] == 2.5


def test_summarize_pr_trends_shrinking() -> None:
    rev_prs = list(reversed(PRS))
    assert summarize_pr_trends(rev_prs)["size_trend"] == "shrinking"


def test_render_velocity_report_markdown() -> None:
    rep = render_velocity_report(COMMITS, prs=PRS)
    assert "## Repository Velocity Report" in rep["markdown"]
    assert "PR Size" in rep["markdown"]
    assert "high" in rep["markdown"]


def test_invalid_inputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        compute_commit_velocity([])
    with pytest.raises(ValueError, match="Invalid ISO timestamp"):
        compute_commit_velocity([{"author": "a", "timestamp": "bad-ts"}])
    with pytest.raises(ValueError):
        summarize_pr_trends([])
    with pytest.raises(ValueError):
        handle_tool_call("unknown_tool", {})


def test_single_commit_and_pr() -> None:
    v = compute_commit_velocity([COMMITS[0]])
    assert v["week_count"] == 1
    p = summarize_pr_trends([PRS[0]])
    assert p["size_trend"] == "stable"


def test_handle_tool_call_and_cli(capsys: pytest.CaptureFixture[str]) -> None:
    assert PLUGIN_ID == "superai-git-commit-stats"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("analyze_author_concentration", {"commits": COMMITS})
    assert out["author_count"] == 2

    assert main(["--list-tools"]) == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert len(payload["tools"]) == 4
