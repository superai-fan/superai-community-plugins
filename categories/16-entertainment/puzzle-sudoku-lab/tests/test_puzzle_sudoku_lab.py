"""Unit tests for puzzle-sudoku-lab plugin."""

from __future__ import annotations

import pytest

from src.puzzle_sudoku_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_sudoku_puzzle,
    get_sudoku_hints,
    grade_sudoku_difficulty,
    handle_tool_call,
    solve_sudoku,
)

CLASSIC_PUZZLE = (
    "530070000"
    "600195000"
    "098000060"
    "800060003"
    "400803001"
    "700020006"
    "060000280"
    "000419005"
    "000080079"
)

CLASSIC_SOLUTION = (
    "534678912"
    "672195348"
    "198342567"
    "859761423"
    "426853791"
    "713924856"
    "961537284"
    "287419635"
    "345286179"
)


def test_solve_classic_unique_puzzle() -> None:
    res = solve_sudoku(CLASSIC_PUZZLE, check_unique=True)
    assert res["solvable"] is True
    assert res["unique"] is True
    assert res["solution_string"] == CLASSIC_SOLUTION
    assert res["clues"] == 30
    assert "+-------+-------+-------+" in res["board"]


def test_solve_detects_conflict_and_unsolvable() -> None:
    conflict = "55" + CLASSIC_PUZZLE[2:]
    cres = solve_sudoku(conflict)
    assert cres["solvable"] is False
    assert len(cres["conflicts"]) >= 1

    # No duplicate clues in any unit, yet cell (1,9) has zero legal digits.
    unsolvable = (
        "123456780"
        + "0" * 18
        + "000000009"
        + "0" * 45
    )
    assert len(unsolvable) == 81
    ures = solve_sudoku(unsolvable)
    assert ures["solvable"] is False
    assert ures["conflicts"] == []


def test_solve_detects_non_unique_puzzle() -> None:
    empty = "0" * 81
    res = solve_sudoku(empty, check_unique=True)
    assert res["solvable"] is True
    assert res["unique"] is False
    assert res["solutions_found"] == 2


def test_grade_classic_puzzle_difficulty() -> None:
    grade = grade_sudoku_difficulty(CLASSIC_PUZZLE)
    assert grade["unique"] is True
    assert grade["clues"] == 30
    assert grade["solved_by_logic_only"] is True
    assert grade["difficulty"] in {"easy", "medium", "hard", "expert"}
    assert grade["technique_counts"]["naked_single"] >= 1


def test_get_hints_returns_actionable_steps() -> None:
    hints = get_sudoku_hints(CLASSIC_PUZZLE, max_steps=4)
    assert hints["hint_count"] == 4
    assert hints["fully_solved_by_hints"] is True
    first = hints["hints"][0]
    assert first["technique"] in {"naked_single", "hidden_single", "naked_pair"}
    assert 1 <= first["row"] <= 9
    assert 1 <= first["col"] <= 9
    assert "reason" in first


def test_generate_seeded_puzzle_is_reproducible_and_unique() -> None:
    p1 = generate_sudoku_puzzle(difficulty="easy", seed=12345)
    p2 = generate_sudoku_puzzle(difficulty="easy", seed=12345)
    assert p1["puzzle_string"] == p2["puzzle_string"]
    assert p1["solution_string"] == p2["solution_string"]
    assert p1["unique"] is True
    assert p1["clues"] <= 40
    verify = solve_sudoku(p1["puzzle_string"], check_unique=True)
    assert verify["solvable"] is True
    assert verify["unique"] is True
    assert verify["solution_string"] == p1["solution_string"]


def test_generate_puzzle_supports_medium_asymmetry() -> None:
    p = generate_sudoku_puzzle(difficulty="medium", seed=77, symmetry=False)
    assert p["unique"] is True
    assert solve_sudoku(p["puzzle_string"])["solution_string"] == p["solution_string"]


def test_handle_tool_call_and_validation_errors() -> None:
    assert PLUGIN_ID == "superai-puzzle-sudoku-lab"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("solve_sudoku", {"puzzle": CLASSIC_PUZZLE})
    assert out["solution_string"] == CLASSIC_SOLUTION
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="81 cells"):
        solve_sudoku("12345")
    with pytest.raises(ValueError, match="Unsupported difficulty"):
        generate_sudoku_puzzle(difficulty="impossible")
    with pytest.raises(ValueError, match="max_steps"):
        get_sudoku_hints(CLASSIC_PUZZLE, max_steps=0)
