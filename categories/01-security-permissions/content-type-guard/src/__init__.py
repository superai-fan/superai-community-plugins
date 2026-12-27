"""SuperAI Upload MIME & Magic-Byte Guard plugin package."""

from .content_type_guard import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
