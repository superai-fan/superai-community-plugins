"""SuperAI Countdown / Boggle Grid Word Finder Lab plugin package."""

from .word_anagram_game import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_board,
    handle_tool_call,
    render_board_html,
    score_words,
    solve_grid,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_board",
    "solve_grid",
    "score_words",
    "render_board_html",
    "handle_tool_call",
]
