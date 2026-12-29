"""SuperAI plugin package for rag-rerank-eval."""

from .rag_rerank_eval import (
    PLUGIN_ID,
    TOOL_SPEC,
    find_optimal_cutoff,
    handle_tool_call,
    measure_score_separation,
    sweep_thresholds,
    sweep_topk,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "find_optimal_cutoff",
    "handle_tool_call",
    "measure_score_separation",
    "sweep_thresholds",
    "sweep_topk",
]
