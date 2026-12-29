"""SuperAI Killer Sudoku Cage & Partition Solver plugin package."""

from .sudoku_killer_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    list_cage_combinations,
    render_killer_svg,
    solve_killer,
    validate_cages,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "list_cage_combinations",
    "validate_cages",
    "solve_killer",
    "render_killer_svg",
    "handle_tool_call",
]
