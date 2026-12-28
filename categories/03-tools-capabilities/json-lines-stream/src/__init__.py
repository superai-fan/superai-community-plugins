"""SuperAI JSON Lines Stream Processor plugin package."""

from .json_lines_stream import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
