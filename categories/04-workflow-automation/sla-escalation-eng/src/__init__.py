"""SuperAI SLA & Escalation Engine plugin package."""

from .sla_escalation_eng import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
