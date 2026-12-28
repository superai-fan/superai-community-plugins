"""Message Dedup Merge plugin package exports."""

from .message_dedup_merge import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
