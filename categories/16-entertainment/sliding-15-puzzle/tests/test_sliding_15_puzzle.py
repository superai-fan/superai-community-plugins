"""Unit tests for sliding-15-puzzle plugin."""

from __future__ import annotations

import pytest

from src.sliding_15_puzzle import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_puzzle_solvability,
    generate_sliding_puzzle,
    handle_tool_call,
    replay_sliding_moves,
    solve_sliding_puzzle,
)


def test_solvability_checks_3x3_and_4x4() -> None:
    ok3 = check_puzzle_solvability([1, 2, 3, 4, 5, 6, 7, 8, 0])
    assert ok3["solvable"] is True
    assert ok3["already_solved"] is True

    bad3 = check_puzzle_solvability([1, 2, 3, 4, 5, 6, 8, 7, 0])
    assert bad3["solvable"] is False
    assert bad3["inversions"] == 1

    ok4 = check_puzzle_solvability(list(range(1, 16)) + [0])
    assert ok4["solvable"] is True


def test_solve_3x3_optimally_and_replay() -> None:
    tiles = [1, 2, 3, 4, 0, 6, 7, 5, 8]
    sol = solve_sliding_puzzle(tiles)
    assert sol["solved"] is True
    assert sol["step_count"] == 2
    rep = replay_sliding_moves(tiles, sol["moves"])
    assert rep["valid"] is True
    assert rep["solved"] is True


def test_solve_harder_3x3_scrambled_puzzle() -> None:
    gen = generate_sliding_puzzle(size=3, scramble_steps=18, seed=42)
    assert gen["solvable"] is True
    sol = solve_sliding_puzzle(gen["tiles"])
    assert sol["solved"] is True
    assert replay_sliding_moves(gen["tiles"], sol["moves"])["solved"] is True


def test_solve_unsolvable_returns_false() -> None:
    res = solve_sliding_puzzle([1, 2, 3, 4, 5, 6, 8, 7, 0])
    assert res["solved"] is False
    assert res["solvable"] is False


def test_generate_4x4_solvable_and_deterministic() -> None:
    p1 = generate_sliding_puzzle(size=4, scramble_steps=12, seed=99)
    p2 = generate_sliding_puzzle(size=4, scramble_steps=12, seed=99)
    assert p1 == p2
    assert p1["solvable"] is True
    assert len(p1["tiles"]) == 16


def test_linear_conflict_detection() -> None:
    # Tiles 2 and 1 swapped in row 0 -> 1 linear conflict
    res = check_puzzle_solvability([2, 1, 3, 4, 5, 6, 7, 8, 0])
    assert res["linear_conflicts"] >= 1
    assert res["heuristic_lower_bound"] > res["manhattan_distance"]


def test_replay_out_of_bounds() -> None:
    bad = replay_sliding_moves([1, 2, 3, 4, 5, 6, 7, 8, 0], "D")
    assert bad["valid"] is False


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-sliding-15-puzzle"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("solve_sliding_puzzle", {"tiles": [1, 2, 3, 4, 5, 6, 7, 0, 8]})
    assert out["moves"] == "R"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="length must be"):
        check_puzzle_solvability([1, 2, 3])
    with pytest.raises(ValueError, match="permutation"):
        check_puzzle_solvability([1, 1, 3, 4, 5, 6, 7, 8, 0])
