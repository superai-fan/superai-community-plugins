"""Offline Query Decomposition & HyDE Spec plugin exports."""

from .rag_query_expand import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_hyde_spec,
    compile_retrieval_plan,
    decompose_query,
    expand_synonyms,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "decompose_query",
    "expand_synonyms",
    "build_hyde_spec",
    "compile_retrieval_plan",
]
