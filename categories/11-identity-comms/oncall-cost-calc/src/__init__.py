"""SuperAI On-Call Stipend Calculator plugin package."""

from .oncall_cost_calc import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
