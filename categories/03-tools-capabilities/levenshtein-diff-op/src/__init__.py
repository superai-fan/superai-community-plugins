"""SuperAI Edit Script & Sequence Alignment plugin package."""

from .levenshtein_diff_op import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
