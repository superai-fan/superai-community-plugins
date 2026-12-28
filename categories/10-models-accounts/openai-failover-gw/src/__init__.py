"""SuperAI OpenAI Failover Gateway plugin package."""

from .openai_failover_gw import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
