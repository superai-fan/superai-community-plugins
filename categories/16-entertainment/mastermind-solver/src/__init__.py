"""SuperAI Mastermind Codebreaker & Knuth Minimax plugin package."""

from .mastermind_solver import (
    PLUGIN_ID,
    TOOL_SPEC,
    filter_candidates,
    handle_tool_call,
    score_guess,
    simulate_game,
    suggest_next_guess,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "score_guess",
    "filter_candidates",
    "suggest_next_guess",
    "simulate_game",
    "handle_tool_call",
]
