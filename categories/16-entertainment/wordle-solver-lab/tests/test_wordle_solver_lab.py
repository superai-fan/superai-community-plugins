"""Unit tests for wordle-solver-lab plugin."""

from __future__ import annotations

import pytest

from src.wordle_solver_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    benchmark_word_solver,
    filter_candidates,
    handle_tool_call,
    rank_entropy_guesses,
    score_word_guess,
)


def test_score_word_guess_exact_and_duplicate_letters() -> None:
    exact = score_word_guess("CRANE", "CRANE")
    assert exact["pattern"] == "GGGGG"
    assert exact["solved"] is True

    dup = score_word_guess("SPEED", "ABIDE")
    assert dup["pattern"] == "BBYBY"

    dup2 = score_word_guess("ALLEY", "APPLE")
    assert dup2["pattern"] == "GYBYB"


def test_filter_candidates_narrows_correctly() -> None:
    cands = ["CRANE", "SLATE", "TRACE", "ALERT", "STARE", "SHARK"]
    res = filter_candidates(
        history=[{"guess": "CRANE", "feedback": "YGGBG"}],
        candidates=cands,
    )
    assert res["remaining_candidates"] == ["TRACE"]

    res2 = filter_candidates(
        history=[{"guess": "SLATE", "feedback": "GGGGY"}],
        candidates=cands,
    )
    assert res2["remaining_count"] == 0


def test_filter_candidates_hard_mode() -> None:
    cands = ["CRANE", "FRAME", "BLAME", "SHADE", "SLATE"]
    res = filter_candidates(
        history=[{"guess": "CRANE", "feedback": "BGGBG"}],
        candidates=cands,
        hard_mode=True,
    )
    assert res["remaining_candidates"] == ["FRAME"]


def test_rank_entropy_guesses_prefers_informative_word() -> None:
    cands = ["BATCH", "CATCH", "HATCH", "MATCH", "PATCH", "WATCH", "CRAMP"]
    # CRAMP shares letters across B/C/H/M/P/W? Wait - use words distinguishing initial letter:
    # A word containing M, P, C splits those candidates far better than repeating _ATCH.
    ranked = rank_entropy_guesses(candidates=cands, guess_pool=["BATCH", "CRAMP"], top_k=2)
    assert ranked["recommended"] == "CRAMP"
    assert ranked["rankings"][0]["entropy_bits"] > ranked["rankings"][1]["entropy_bits"]


def test_rank_entropy_single_candidate() -> None:
    res = rank_entropy_guesses(candidates=["ORBIT"])
    assert res["recommended"] == "ORBIT"
    assert res["max_possible_bits"] == 0.0


def test_benchmark_word_solver_solves_small_list() -> None:
    words = ["CRANE", "SLATE", "TRACE", "ORBIT", "MUSIC", "CLOUD", "FRAME", "BRICK"]
    bench = benchmark_word_solver(targets=words, word_list=words, max_attempts=6)
    assert bench["win_rate"] == 1.0
    assert bench["average_guesses"] <= 4.0
    assert bench["target_count"] == 8


def test_benchmark_hard_mode() -> None:
    words = ["APPLE", "GRAPE", "MANGO", "PEACH", "LEMON"]
    bench = benchmark_word_solver(targets=["APPLE", "MANGO"], word_list=words, hard_mode=True)
    assert bench["win_rate"] == 1.0
    assert bench["hard_mode"] is True


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-wordle-solver-lab"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("score_word_guess", {"guess": "APPLE", "target": "AMPLE"})
    assert out["pattern"] == "GBGGG"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="length"):
        score_word_guess("CAT", "DOGS")
    with pytest.raises(ValueError, match="G, Y, B"):
        filter_candidates([{"guess": "CRANE", "feedback": "GXXBG"}])
    with pytest.raises(ValueError, match="cannot be empty"):
        benchmark_word_solver([])
