"""Public package exports for wordle-solver-lab."""

from .wordle_solver_lab import (
    DEFAULT_WORD_LIST,
    PLUGIN_ID,
    TOOL_SPEC,
    benchmark_word_solver,
    filter_candidates,
    handle_tool_call,
    rank_entropy_guesses,
    score_word_guess,
)

__all__ = [
    "DEFAULT_WORD_LIST",
    "PLUGIN_ID",
    "TOOL_SPEC",
    "benchmark_word_solver",
    "filter_candidates",
    "handle_tool_call",
    "rank_entropy_guesses",
    "score_word_guess",
]
