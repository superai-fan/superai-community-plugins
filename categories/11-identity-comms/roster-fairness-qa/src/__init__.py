"""SuperAI Roster Fairness Auditor plugin package."""

from .roster_fairness_qa import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
