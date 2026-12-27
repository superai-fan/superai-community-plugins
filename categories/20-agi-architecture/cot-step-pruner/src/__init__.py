"""SuperAI plugin package for cot-step-pruner."""

from .cot_step_pruner import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_redundancy,
    compare_traces,
    extract_skeleton,
    handle_tool_call,
    prune_trace,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_redundancy",
    "compare_traces",
    "extract_skeleton",
    "handle_tool_call",
    "prune_trace",
]
