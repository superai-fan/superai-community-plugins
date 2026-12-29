"""SuperAI Rate Limit Governor plugin package."""

from .rate_limit_governor import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
