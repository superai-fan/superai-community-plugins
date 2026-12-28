"""Unit tests for pr-reviewer-fair."""

from __future__ import annotations

import json
import pytest

from src.pr_reviewer_fair import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_review_equity,
    detect_rubber_stamps,
    handle_tool_call,
    main,
    render_equity_report,
    suggest_review_rotation,
)


SKEWED_REVIEWS = [
    {"pr_id": 1, "reviewer": "alice", "response_hours": 1.0, "review_minutes": 25, "comments": 4, "changed_lines": 200, "approved": True, "module": "core"},
    {"pr_id": 2, "reviewer": "alice", "response_hours": 2.0, "review_minutes": 30, "comments": 3, "changed_lines": 180, "approved": True, "module": "core"},
    {"pr_id": 3, "reviewer": "alice", "response_hours": 3.0, "review_minutes": 20, "comments": 2, "changed_lines": 140, "approved": True, "module": "api"},
    {"pr_id": 4, "reviewer": "alice", "response_hours": 2.5, "review_minutes": 40, "comments": 5, "changed_lines": 320, "approved": True, "module": "api"},
    {"pr_id": 5, "reviewer": "alice", "response_hours": 1.5, "review_minutes": 18, "comments": 2, "changed_lines": 90, "approved": True, "module": "core"},
    {"pr_id": 6, "reviewer": "alice", "response_hours": 4.0, "review_minutes": 35, "comments": 4, "changed_lines": 260, "approved": True, "module": "auth"},
    {"pr_id": 7, "reviewer": "bob", "response_hours": 10.0, "review_minutes": 2.0, "comments": 0, "changed_lines": 190, "approved": True, "module": "ui"},
    {"pr_id": 8, "reviewer": "carol", "response_hours": 5.0, "review_minutes": 15.0, "comments": 1, "changed_lines": 100, "approved": True, "module": "docs"},
]


def test_analyze_review_equity_detects_skew_and_bus_factor():
    eq = analyze_review_equity(SKEWED_REVIEWS, team_members=["alice", "bob", "carol", "dave"])
    assert eq["total_reviews"] == 8
    assert eq["reviewer_count"] == 4
    assert eq["top_reviewer"] == "alice"
    assert eq["top_reviewer_share_pct"] == 75.0
    assert eq["bus_factor_50pct"] == 1
    assert eq["volume_gini"] >= 0.5


def test_analyze_review_equity_balanced_team_has_zero_gini():
    even = [
        {"pr_id": 1, "reviewer": "a", "response_hours": 2.0, "approved": True},
        {"pr_id": 2, "reviewer": "b", "response_hours": 2.0, "approved": True},
        {"pr_id": 3, "reviewer": "c", "response_hours": 2.0, "approved": True},
    ]
    eq = analyze_review_equity(even)
    assert eq["volume_gini"] == 0.0
    assert eq["equity_band"] == "balanced"


def test_detect_rubber_stamps_flags_fast_zero_comment_approval():
    rs = detect_rubber_stamps(SKEWED_REVIEWS, max_minutes=5.0, min_changed_lines=80)
    assert rs["rubber_stamp_count"] == 1
    assert rs["flagged_reviews"][0]["reviewer"] == "bob"
    bob = next(r for r in rs["by_reviewer"] if r["reviewer"] == "bob")
    assert bob["rubber_stamp_pct"] == 100.0


def test_suggest_review_rotation_pairs_heavy_and_light():
    rot = suggest_review_rotation(SKEWED_REVIEWS, team_members=["alice", "bob", "carol", "dave"])
    assert "alice" in rot["overloaded"]
    assert "dave" in rot["underutilized"]
    assert len(rot["recommendations"]) >= 1
    assert rot["recommendations"][0]["from_reviewer"] == "alice"


def test_render_equity_report_markdown():
    rep = render_equity_report(SKEWED_REVIEWS, team_name="platform-core", team_members=["alice", "bob", "carol", "dave"])
    md = rep["markdown"]
    assert "# Code Review Equity Report: platform-core" in md
    assert "Volume Gini index" in md
    assert "Rotation Suggestions" in md


def test_empty_reviews_handled_gracefully():
    eq = analyze_review_equity([])
    assert eq["total_reviews"] == 0
    assert eq["volume_gini"] == 0.0
    rot = suggest_review_rotation([])
    assert rot["recommendations"] == []


def test_validation_errors():
    with pytest.raises(ValueError, match="non-empty 'reviewer'"):
        analyze_review_equity([{"pr_id": 99}])
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("invalid_tool", {})


def test_handle_tool_call_and_cli_list_tools(capsys):
    res = handle_tool_call("detect_rubber_stamps", {"reviews": SKEWED_REVIEWS})
    assert res["rubber_stamp_count"] == 1
    assert PLUGIN_ID == "superai-pr-reviewer-fair"
    assert len(TOOL_SPEC) == 4
    code = main(["--list-tools"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["plugin_id"] == PLUGIN_ID
    assert {t["name"] for t in payload["tools"]} == {
        "analyze_review_equity",
        "detect_rubber_stamps",
        "suggest_review_rotation",
        "render_equity_report",
    }
