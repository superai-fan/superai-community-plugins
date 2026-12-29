"""SuperAI plugin package for rag-hybrid-split."""

from .rag_hybrid_split import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_hierarchy,
    expand_child_hits,
    handle_tool_call,
    render_index_outline,
    split_hierarchical,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_hierarchy",
    "expand_child_hits",
    "handle_tool_call",
    "render_index_outline",
    "split_hierarchical",
]
