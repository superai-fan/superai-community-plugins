"""SuperAI Model Routing Policy Engine plugin package."""

from .model_route_policy import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
