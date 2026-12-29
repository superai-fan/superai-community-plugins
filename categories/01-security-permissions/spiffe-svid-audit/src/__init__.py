"""SuperAI plugin package exports for spiffe-svid-audit."""

from .spiffe_svid_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
