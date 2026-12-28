"""SuperAI Statistical Text Profiler plugin package."""

from .markov_text_stats import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
