"""Unit tests for sokoban-level-lab plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.sokoban_level_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_sokoban_svg,
    handle_tool_call,
    replay_sokoban_moves,
    solve_sokoban,
    validate_sokoban_level,
)

SIMPLE_LEVEL = [
    "######",
    "#@ $.#",
    "######",
]

TWO_BOX_LEVEL = [
    "#######",
    "#  .  #",
    "#  $  #",
    "#. $@ #",
    "#######",
]


def test_validate_simple_level() -> None:
    res = validate_sokoban_level(SIMPLE_LEVEL)
    assert res["valid"] is True
    assert res["box_count"] == 1
    assert res["goal_count"] == 1


def test_validate_detects_mismatch_and_deadlock() -> None:
    bad = [
        "#####",
        "#@ $#",
        "#####",
    ]
    res = validate_sokoban_level(bad)
    assert res["valid"] is False
    codes = {i["code"] for i in res["issues"]}
    assert "box_goal_mismatch" in codes
    assert "initial_deadlock" in codes


def test_solve_simple_and_two_box_levels() -> None:
    sol = solve_sokoban(SIMPLE_LEVEL)
    assert sol["solved"] is True
    assert sol["step_count"] == 2
    assert sol["push_count"] == 1

    sol2 = solve_sokoban(TWO_BOX_LEVEL)
    assert sol2["solved"] is True
    replayed = replay_sokoban_moves(TWO_BOX_LEVEL, sol2["moves"])
    assert replayed["valid"] is True
    assert replayed["solved"] is True


def test_solve_already_solved_level() -> None:
    done = [
        "#####",
        "#@* #",
        "#####",
    ]
    res = solve_sokoban(done)
    assert res["solved"] is True
    assert res["step_count"] == 0


def test_replay_detects_illegal_wall_bump() -> None:
    bad = replay_sokoban_moves(SIMPLE_LEVEL, "u")
    assert bad["valid"] is False
    assert "wall" in bad["error"].lower()


def test_solve_unsolvable_corner_box() -> None:
    stuck = [
        "#####",
        "#$  #",
        "# @.#",
        "#####",
    ]
    res = solve_sokoban(stuck)
    assert res["solved"] is False


def test_export_sokoban_svg_zero_cdn() -> None:
    out = export_sokoban_svg(TWO_BOX_LEVEL, cell_size=28, title="Push <Box>")
    assert out["zero_cdn"] is True
    assert "<script" not in out["svg"]
    assert "<circle " in out["svg"]
    ET.fromstring(out["svg"])


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-sokoban-level-lab"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("solve_sokoban", {"rows": SIMPLE_LEVEL})
    assert out["solved"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="cannot be empty"):
        validate_sokoban_level([])
    with pytest.raises(ValueError, match="Invalid Sokoban"):
        replay_sokoban_moves(["###"], "r")
