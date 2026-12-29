"""SuperAI Bracket & Quiz Difficulty Curve Modeler plugin package."""

from .trivia_match_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_lifeline_impact,
    handle_tool_call,
    model_survival_curve,
    simulate_tournament,
    tune_difficulty_curve,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "model_survival_curve",
    "simulate_tournament",
    "tune_difficulty_curve",
    "compare_lifeline_impact",
    "handle_tool_call",
]
