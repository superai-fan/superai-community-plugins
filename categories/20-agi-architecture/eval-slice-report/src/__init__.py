"""Subgroup & Stratified Eval Breakdown Lab plugin exports."""

from .eval_slice_report import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_runs_sliced,
    detect_simpson_paradox,
    find_worst_groups,
    handle_tool_call,
    slice_metrics,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "slice_metrics",
    "find_worst_groups",
    "compare_runs_sliced",
    "detect_simpson_paradox",
]
