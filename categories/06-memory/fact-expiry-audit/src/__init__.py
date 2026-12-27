"""SuperAI Fact Expiry Audit plugin package."""

from .fact_expiry_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
