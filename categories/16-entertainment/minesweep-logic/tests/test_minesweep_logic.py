"""Unit tests for minesweep-logic plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.minesweep_logic import (
    PLUGIN_ID,
    TOOL_SPEC,
    deduce_minesweeper_moves,
    export_minesweeper_svg,
    generate_minesweeper_board,
    handle_tool_call,
    solve_minesweeper_logic,
)


def test_deduce_single_cell_safe_and_mine() -> None:
    rows = [
        "F1?",
        "...",
    ]
    res = deduce_minesweeper_moves(rows)
    assert res["safe_moves"] == [[0, 2]]
    assert res["mine_flags"] == []

    rows2 = [
        "1?",
        "..",
    ]
    res2 = deduce_minesweeper_moves(rows2)
    assert res2["mine_flags"] == [[0, 1]]


def test_deduce_subset_difference_rule() -> None:
    # Classic 1-2 pattern against wall:
    # Row 0: ? ? ?
    # Row 1: 1 2 1
    # Clue (1,0)=1 covers {(0,0),(0,1)}; clue (1,1)=2 covers {(0,0),(0,1),(0,2)}
    # Difference {(0,2)} must be a mine!
    rows = [
        "???",
        "121",
        "...",
    ]
    res = deduce_minesweeper_moves(rows)
    assert [0, 2] in res["mine_flags"]
    assert [0, 0] in res["mine_flags"]


def test_generate_board_safe_opening_and_determinism() -> None:
    b1 = generate_minesweeper_board(width=8, height=8, mines=8, start=[4, 4], seed=42, require_solvable=True)
    b2 = generate_minesweeper_board(width=8, height=8, mines=8, start=[4, 4], seed=42, require_solvable=True)
    assert b1["mine_rows"] == b2["mine_rows"]
    assert b1["solvable_no_guess"] is True
    assert b1["mine_rows"][4][4] != "*"


def test_solve_minesweeper_logic_full_clear() -> None:
    mine_rows = [
        "*1...",
        "11...",
        ".....",
        ".....",
    ]
    res = solve_minesweeper_logic(mine_rows, start=[3, 4])
    assert res["solvable_no_guess"] is True
    assert res["remaining_unrevealed_safe"] == 0


def test_solve_minesweeper_detects_forced_guess() -> None:
    # 2x2 right-hand corner with mine at (0,3) leaves (0,3) and (1,3) ambiguous from (0,0).
    ambiguous = [
        "..1*",
        "..11",
    ]
    res = solve_minesweeper_logic(ambiguous, start=[0, 0])
    assert res["solvable_no_guess"] is False
    assert res["remaining_unrevealed_safe"] == 1


def test_export_minesweeper_svg_zero_cdn() -> None:
    rows = [
        "?F1.",
        "*1..",
    ]
    out = export_minesweeper_svg(rows, cell_size=24, title="Sweep <Test>")
    assert out["zero_cdn"] is True
    assert "<script" not in out["svg"]
    assert "<circle " in out["svg"]
    ET.fromstring(out["svg"])


def test_deduce_rejects_contradictory_clue() -> None:
    with pytest.raises(ValueError, match="Contradictory clue"):
        deduce_minesweeper_moves(["F1F"])


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-minesweep-logic"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("deduce_minesweeper_moves", {"rows": ["1?", ".."]})
    assert out["mine_flags"] == [[0, 1]]
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("bad", {})
    with pytest.raises(ValueError, match="between 4 and 20"):
        generate_minesweeper_board(width=2, height=2, mines=1)
    with pytest.raises(ValueError, match="contains a mine"):
        solve_minesweeper_logic(["*.", ".."], start=[0, 0])
