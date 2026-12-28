"""SuperAI CQRS & Projection Validator plugin package."""

from .event_sourcing_cqrs import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
