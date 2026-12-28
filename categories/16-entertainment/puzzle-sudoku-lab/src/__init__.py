"""Public package exports for puzzle-sudoku-lab."""

from .puzzle_sudoku_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_sudoku_puzzle,
    get_sudoku_hints,
    grade_sudoku_difficulty,
    handle_tool_call,
    solve_sudoku,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_sudoku_puzzle",
    "get_sudoku_hints",
    "grade_sudoku_difficulty",
    "handle_tool_call",
    "solve_sudoku",
]
