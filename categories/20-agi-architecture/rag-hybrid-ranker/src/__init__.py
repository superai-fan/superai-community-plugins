"""SuperAI plugin package for rag-hybrid-ranker."""

from .rag_hybrid_ranker import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_fusion_methods,
    fuse_rankings,
    handle_tool_call,
    measure_ranking_metrics,
    mmr_rerank,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_fusion_methods",
    "fuse_rankings",
    "handle_tool_call",
    "measure_ranking_metrics",
    "mmr_rerank",
]
