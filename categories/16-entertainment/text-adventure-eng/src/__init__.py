"""Text Adventure Engine plugin package exports."""

from .text_adventure_eng import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
