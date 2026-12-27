"""Paired Bootstrap & Permutation Eval Lab plugin exports."""

from .eval_bootstrap_ci import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_score_vectors,
    compute_effect_size,
    handle_tool_call,
    paired_bootstrap_ci,
    permutation_significance,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "paired_bootstrap_ci",
    "permutation_significance",
    "compute_effect_size",
    "compare_score_vectors",
]
