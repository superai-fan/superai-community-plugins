"""SuperAI Citation & Grounding Verifier plugin package."""

from .citation_halluc_qa import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
