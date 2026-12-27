"""SuperAI Channel Routing Rule Engine plugin package."""

from .channel_route_rules import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
