"""SuperAI Webhook Event Schema Linter plugin package."""

from .webhook_schema_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
