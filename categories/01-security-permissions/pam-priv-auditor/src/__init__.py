"""SuperAI plugin package exports for pam-priv-auditor."""

from .pam_priv_auditor import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
