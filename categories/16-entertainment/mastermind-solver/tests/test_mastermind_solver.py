"""Unit tests for mastermind-solver."""

import pytest

from src.mastermind_solver import (
    PLUGIN_ID,
    TOOL_SPEC,
    filter_candidates,
    handle_tool_call,
    score_guess,
    simulate_game,
    suggest_next_guess,
)


def test_plugin_metadata_and_tool_spec() -> None:
    assert PLUGIN_ID == "superai-mastermind-solver"
    assert {t["name"] for t in TOOL_SPEC} == {
        "score_guess",
        "filter_candidates",
        "suggest_next_guess",
        "simulate_game",
    }


def test_score_guess_exact_and_duplicates() -> None:
    res = score_guess([0, 1, 2, 3], [0, 2, 4, 3])
    assert res["blacks"] == 2
    assert res["whites"] == 1
    assert res["solved"] is False

    dup = score_guess([1, 1, 2, 3], [1, 2, 1, 1])
    assert dup["blacks"] == 1
    assert dup["whites"] == 2


def test_filter_candidates_and_contradiction() -> None:
    res = filter_candidates(
        [{"guess": [0, 0, 1, 1], "blacks": 4, "whites": 0}],
        code_length=4,
        colors=6,
    )
    assert res["remaining_count"] == 1
    assert res["solved"] is True

    bad = filter_candidates(
        [
            {"guess": [0, 0, 0, 0], "blacks": 4, "whites": 0},
            {"guess": [0, 0, 0, 0], "blacks": 0, "whites": 0},
        ],
        code_length=4,
        colors=4,
    )
    assert bad["consistent"] is False
    assert bad["remaining_count"] == 0


def test_suggest_next_guess_opener_and_followup() -> None:
    opener = suggest_next_guess([], code_length=4, colors=6, strategy="minimax")
    assert opener["suggested_guess"] == [0, 0, 1, 1]
    assert opener["remaining_count"] == 1296

    nxt = suggest_next_guess(
        [{"guess": [0, 0, 1, 1], "blacks": 1, "whites": 2}],
        code_length=4,
        colors=6,
        strategy="entropy",
    )
    assert nxt["consistent"] is True
    assert len(nxt["suggested_guess"]) == 4
    assert nxt["entropy_bits"] > 0


def test_simulate_game_minimax_solves_within_five_turns() -> None:
    sim = simulate_game([3, 5, 1, 2], colors=6, strategy="minimax", max_turns=8)
    assert sim["solved"] is True
    assert sim["turns_used"] <= 6
    assert sim["trace"][-1]["blacks"] == 4


def test_simulate_game_entropy_no_duplicates() -> None:
    sim = simulate_game([3, 1, 0, 2], colors=6, allow_duplicates=False, strategy="entropy")
    assert sim["solved"] is True
    assert sim["turns_used"] <= 6


def test_suggest_next_guess_contradictory_history() -> None:
    res = suggest_next_guess(
        [{"guess": [0, 1, 2], "blacks": 3, "whites": 1}],
        code_length=3,
        colors=4,
    )
    assert res["consistent"] is False
    assert res["suggested_guess"] is None


def test_dispatch_and_validation_errors() -> None:
    out = handle_tool_call("score_guess", {"secret": [1, 2, 3], "guess": [1, 2, 3]})
    assert out["solved"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("missing", {})
    with pytest.raises(ValueError, match="equal length"):
        score_guess([0, 1], [0, 1, 2])
    with pytest.raises(ValueError, match="duplicate"):
        simulate_game([1, 1, 2], colors=4, allow_duplicates=False)
