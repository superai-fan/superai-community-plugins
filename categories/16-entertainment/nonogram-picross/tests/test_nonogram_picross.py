"""Unit tests for nonogram-picross plugin."""

from __future__ import annotations

import xml.etree.ElementTree as ET

import pytest

from src.nonogram_picross import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_nonogram_svg,
    generate_nonogram_clues,
    handle_tool_call,
    solve_nonogram,
    validate_nonogram_clues,
)

HEART_ROWS = [
    ".#.#.",
    "#####",
    "#####",
    ".###.",
    "..#..",
]


def test_generate_clues_for_heart() -> None:
    res = generate_nonogram_clues(HEART_ROWS, check_unique=True)
    assert res["row_clues"] == [[1, 1], [5], [5], [3], [1]]
    assert res["col_clues"] == [[2], [4], [4], [4], [2]]
    assert res["unique"] is True
    assert res["solved_by_logic_only"] is True
    assert res["filled_cells"] == 16


def test_solve_heart_nonogram_uniquely() -> None:
    res = solve_nonogram([[1, 1], [5], [5], [3], [1]], [[2], [4], [4], [4], [2]])
    assert res["solvable"] is True
    assert res["unique"] is True
    assert res["solution_rows"] == HEART_ROWS


def test_detects_non_unique_diagonal_clues() -> None:
    res = solve_nonogram([[1], [1]], [[1], [1]], check_unique=True)
    assert res["solvable"] is True
    assert res["unique"] is False
    assert res["solutions_found"] == 2


def test_handles_empty_rows_and_cols() -> None:
    rows = ["...", ".#.", "..."]
    gen = generate_nonogram_clues(rows)
    assert gen["row_clues"] == [[0], [1], [0]]
    assert gen["col_clues"] == [[0], [1], [0]]
    solved = solve_nonogram(gen["row_clues"], gen["col_clues"])
    assert solved["unique"] is True
    assert solved["solution_rows"] == rows


def test_validate_nonogram_clues_catches_errors() -> None:
    bad_sum = validate_nonogram_clues([[2], [1]], [[1], [1]])
    assert bad_sum["valid"] is False
    assert any(i["code"] == "sum_mismatch" for i in bad_sum["issues"])

    overflow = validate_nonogram_clues([[2, 2]], [[1], [1], [1]])
    assert overflow["valid"] is False
    assert any(i["code"] == "row_overflow" for i in overflow["issues"])


def test_export_nonogram_svg_blank_and_solved() -> None:
    blank = export_nonogram_svg([[1, 1], [5], [5], [3], [1]], [[2], [4], [4], [4], [2]], title="Heart <Puzzle>")
    assert blank["zero_cdn"] is True
    assert "<script" not in blank["svg"]
    ET.fromstring(blank["svg"])

    solved = export_nonogram_svg([[1, 1], [5], [5], [3], [1]], [[2], [4], [4], [4], [2]], solution_rows=HEART_ROWS)
    assert 'fill="#0f172a"' in solved["svg"]
    ET.fromstring(solved["svg"])


def test_solve_impossible_clues() -> None:
    res = solve_nonogram([[3], [0], [0]], [[2], [1], [0]])
    assert res["solvable"] is False


def test_handle_tool_call_and_errors() -> None:
    assert PLUGIN_ID == "superai-nonogram-picross"
    assert len(TOOL_SPEC) == 4
    out = handle_tool_call("generate_nonogram_clues", {"rows": HEART_ROWS})
    assert out["unique"] is True
    with pytest.raises(ValueError, match="Unknown tool"):
        handle_tool_call("nope", {})
    with pytest.raises(ValueError, match="cannot be empty"):
        generate_nonogram_clues([])
    with pytest.raises(ValueError, match="positive"):
        validate_nonogram_clues([[-1]], [[1]])
