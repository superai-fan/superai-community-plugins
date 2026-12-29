"""SuperAI Generalized N×N K-in-a-Row & Gravity Lab plugin package."""

from .tic_tac_toe_nxn import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_threats,
    handle_tool_call,
    render_board,
    solve_best_move,
    validate_board,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "validate_board",
    "analyze_threats",
    "solve_best_move",
    "render_board",
    "handle_tool_call",
]
