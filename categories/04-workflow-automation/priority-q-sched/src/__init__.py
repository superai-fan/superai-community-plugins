"""SuperAI WFQ & DRR Queue Scheduler plugin package."""

from .priority_q_sched import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
