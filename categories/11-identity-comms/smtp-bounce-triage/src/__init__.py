"""SuperAI SMTP Bounce & DSN Triage plugin package."""

from .smtp_bounce_triage import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
