"""SuperAI plugin package for rag-chunk-tuner."""

from .rag_chunk_tuner import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_chunks,
    measure_recall,
    chunk_document,
    compare_strategies,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_chunks",
    "measure_recall",
    "chunk_document",
    "compare_strategies",
    "handle_tool_call",
]
