"""SuperAI LLM Failover SLA Simulator plugin package."""

from .fallback_sla_sim import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
