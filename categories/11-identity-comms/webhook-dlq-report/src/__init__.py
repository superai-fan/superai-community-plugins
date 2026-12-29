"""SuperAI Webhook Delivery Scorecard plugin package."""

from .webhook_dlq_report import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
