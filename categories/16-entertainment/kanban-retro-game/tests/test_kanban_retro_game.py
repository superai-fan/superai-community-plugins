"""Unit tests for kanban-retro-game plugin."""

from __future__ import annotations

import pytest

from src.kanban_retro_game import (
    PLUGIN_ID,
    TOOL_SPEC,
    cluster_retro_notes,
    deal_retro_session,
    export_action_cards,
    handle_tool_call,
    tally_dot_votes,
)


def test_deal_retro_session_is_deterministic() -> None:
    s1 = deal_retro_session("sailboat", icebreaker_count=2, participants=["Alice", "Bob", "Carol"], seed=7)
    s2 = deal_retro_session("sailboat", icebreaker_count=2, participants=["Alice", "Bob", "Carol"], seed=7)
    assert s1 == s2
    assert len(s1["columns"]) == 4
    assert len(s1["icebreakers"]) == 2
    assert sorted(s1["speaking_order"]) == ["Alice", "Bob", "Carol"]


def test_deal_all_retro_formats() -> None:
    for fmt in ("start_stop_continue", "sailboat", "four_ls", "mad_sad_glad"):
        res = deal_retro_session(fmt, icebreaker_count=1)
        assert res["format"] == fmt
        assert len(res["columns"]) >= 3


def test_tally_dot_votes_enforces_budget_and_ties() -> None:
    votes = [
        {"voter": "alice", "item_id": "a", "count": 2},
        {"voter": "alice", "item_id": "b", "count": 2},  # exceeds budget=3
        {"voter": "bob", "item_id": "b", "count": 2},
    ]
    res = tally_dot_votes(votes, items={"a": "Fix flaky CI", "b": "Improve docs"}, budget_per_voter=3)
    assert res["total_accepted_votes"] == 4
    assert res["rejected_count"] == 1
    assert res["rejected"][0]["reason"] == "budget_exceeded"
    assert res["tied_for_first"] is True


def test_tally_rejects_bad_vote_records() -> None:
    res = tally_dot_votes([{"voter": "", "item_id": "x"}, {"voter": "bob", "item_id": "x", "count": 0}])
    assert res["rejected_count"] == 2
    assert res["total_accepted_votes"] == 0


def test_cluster_retro_notes_groups_shared_keywords() -> None:
    notes = [
        {"id": "n1", "text": "Testing pipeline runs slowly on release", "column": "stop"},
        {"id": "n2", "text": "Automate testing checks before merge", "column": "start"},
        {"id": "n3", "text": "Pair debugging saved hours", "column": "continue"},
    ]
    res = cluster_retro_notes(notes)
    assert res["note_count"] == 3
    themes = {c["theme"]: c["size"] for c in res["clusters"]}
    assert themes["testing"] == 2
    assert themes["other"] == 1


def test_export_action_cards_flags_missing_owner() -> None:
    out = export_action_cards(
        [
            {"title": "Shard CI tests", "owner": "Alice", "due": "2026-07-10", "priority": "high"},
            {"title": "Update onboarding doc"},
        ],
        sprint_name="Sprint 24",
    )
    assert out["action_count"] == 2
    assert out["unassigned_count"] == 1
    assert len(out["warnings"]) == 1
    assert "ACT-01" in out["markdown"]
    assert "Unassigned" in out["markdown"]


def test_cluster_empty_and_action_validation() -> None:
    with pytest.raises(ValueError, match="cannot be empty"):
        cluster_retro_notes([])
    with pytest.raises(ValueError, match="missing a title"):
        export_action_cards([{"owner": "Bob"}])


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-kanban-retro-game"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("deal_retro_session", {"format": "four_ls"})
    assert len(out["columns"]) == 4
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Unsupported format"):
        deal_retro_session("invalid_format")
