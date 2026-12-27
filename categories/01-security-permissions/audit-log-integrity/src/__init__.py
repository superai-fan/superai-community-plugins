"""SuperAI Audit Log Hash-Chain & Merkle Verifier plugin package."""

from .audit_log_integrity import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
