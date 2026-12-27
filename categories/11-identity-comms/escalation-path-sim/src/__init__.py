"""SuperAI On-Call Escalation Simulator plugin package."""

from .escalation_path_sim import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
