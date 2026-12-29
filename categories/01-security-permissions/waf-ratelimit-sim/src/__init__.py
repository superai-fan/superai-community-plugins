"""SuperAI plugin package exports for waf-ratelimit-sim."""

from .waf_ratelimit_sim import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
