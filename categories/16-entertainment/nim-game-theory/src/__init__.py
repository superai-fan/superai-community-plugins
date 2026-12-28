"""SuperAI Nim, Sprague-Grundy & Impartial Game Lab plugin package."""

from .nim_game_theory import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_nim,
    analyze_wythoff_or_takeaway,
    compute_subtraction_grundy,
    handle_tool_call,
    simulate_nim_match,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_nim",
    "compute_subtraction_grundy",
    "analyze_wythoff_or_takeaway",
    "simulate_nim_match",
    "handle_tool_call",
]
