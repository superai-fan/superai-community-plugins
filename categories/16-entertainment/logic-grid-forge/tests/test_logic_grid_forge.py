"""Unit tests for logic-grid-forge plugin."""

from __future__ import annotations

import pytest

from src.logic_grid_forge import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_user_solution,
    get_logic_preset,
    handle_tool_call,
    solve_logic_grid,
    verify_clue_uniqueness,
)


def test_tea_house_preset_solves_uniquely() -> None:
    preset = get_logic_preset("tea_house", include_solution=True)
    assert preset["unique"] is True
    assert preset["solution"][0]["guest"] == "Lin"
    assert "Oolong" in preset["ascii_table"]


def test_studio_desks_preset_solves_uniquely() -> None:
    preset = get_logic_preset("studio_desks", include_solution=True)
    assert preset["unique"] is True
    assert len(preset["solution"]) == 4


def test_verify_clue_uniqueness_and_redundancy() -> None:
    cats = {"person": ["A", "B"], "pet": ["cat", "dog"]}
    clues = [
        {"type": "same", "a": ["person", "A"], "b": ["pet", "cat"]},
        {"type": "at_position", "a": ["person", "A"], "position": 1},
        {"type": "same", "a": ["person", "B"], "b": ["pet", "dog"]},  # redundant
    ]
    res = verify_clue_uniqueness(cats, clues, check_redundant=True)
    assert res["unique"] is True
    assert 2 in res["redundant_clue_indices"]
    assert res["minimal_clue_set"] is False


def test_underconstrained_puzzle_has_multiple_solutions() -> None:
    cats = {"person": ["A", "B"], "color": ["red", "blue"]}
    clues = [{"type": "same", "a": ["person", "A"], "b": ["color", "red"]}]
    res = solve_logic_grid(cats, clues, max_solutions=5)
    assert res["solvable"] is True
    assert res["unique"] is False
    assert res["solution_count"] == 2


def test_contradictory_clues_unsolvable() -> None:
    cats = {"person": ["A", "B"], "color": ["red", "blue"]}
    clues = [
        {"type": "same", "a": ["person", "A"], "b": ["color", "red"]},
        {"type": "not_same", "a": ["person", "A"], "b": ["color", "red"]},
    ]
    res = solve_logic_grid(cats, clues)
    assert res["solvable"] is False
    assert res["solution_count"] == 0


def test_check_user_solution_passes_and_catches_violation() -> None:
    preset = get_logic_preset("tea_house", include_solution=True)
    ok = check_user_solution(preset["categories"], preset["clues"], preset["solution"])
    assert ok["valid"] is True
    assert ok["violations"] == []

    bad_rows = [dict(r) for r in preset["solution"]]
    bad_rows[0]["tea"], bad_rows[1]["tea"] = bad_rows[1]["tea"], bad_rows[0]["tea"]
    bad = check_user_solution(preset["categories"], preset["clues"], bad_rows)
    assert bad["valid"] is False
    assert len(bad["violations"]) >= 1


def test_before_and_adjacent_clue_types() -> None:
    cats = {"runner": ["R1", "R2", "R3"], "lane": ["L1", "L2", "L3"]}
    clues = [
        {"type": "before", "a": ["runner", "R1"], "b": ["runner", "R3"]},
        {"type": "at_position", "a": ["runner", "R2"], "position": 2},
        {"type": "adjacent", "a": ["lane", "L1"], "b": ["runner", "R2"]},
        {"type": "at_position", "a": ["lane", "L1"], "position": 1},
        {"type": "same", "a": ["runner", "R2"], "b": ["lane", "L2"]},
    ]
    res = solve_logic_grid(cats, clues)
    assert res["unique"] is True
    assert [row["runner"] for row in res["solutions"][0]] == ["R1", "R2", "R3"]


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-logic-grid-forge"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("get_logic_preset", {"preset": "tea_house"})
    assert out["preset"] == "tea_house"
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="Unknown preset"):
        get_logic_preset("missing")
    with pytest.raises(ValueError, match="unsupported type"):
        solve_logic_grid({"a": ["1", "2"], "b": ["x", "y"]}, [{"type": "xor", "a": ["a", "1"], "b": ["b", "x"]}])
