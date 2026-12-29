"""SuperAI Webhook Subscription Lifecycle plugin package."""

from .webhook_oauth_kit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
