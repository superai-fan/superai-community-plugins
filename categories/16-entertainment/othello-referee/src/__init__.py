"""SuperAI Reversi / Othello Rules & Mobility Engine plugin package."""

from .othello_referee import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_moves,
    evaluate_position,
    handle_tool_call,
    legal_moves,
    render_board,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "legal_moves",
    "apply_moves",
    "evaluate_position",
    "render_board",
    "handle_tool_call",
]
