"""SuperAI Tool Call JSON Repair plugin package."""

from .tool_call_repair import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
