"""SuperAI plugin package for token-usage-board."""

from .token_usage_board import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
