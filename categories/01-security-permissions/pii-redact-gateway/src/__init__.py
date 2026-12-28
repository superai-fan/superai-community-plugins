"""SuperAI PII Redact Gateway plugin package."""

from .pii_redact_gateway import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
