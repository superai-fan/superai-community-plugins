"""RAG Chunking Evaluator plugin package."""

from .rag_chunk_eval import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
