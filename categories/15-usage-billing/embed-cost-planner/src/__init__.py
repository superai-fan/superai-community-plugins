"""SuperAI plugin package for Vector Embedding & Index Storage Cost Planner."""

from .embed_cost_planner import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_quantization_options,
    estimate_embedding_fees,
    estimate_index_footprint,
    handle_tool_call,
    plan_rag_index_budget,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_quantization_options",
    "estimate_embedding_fees",
    "estimate_index_footprint",
    "handle_tool_call",
    "plan_rag_index_budget",
]
