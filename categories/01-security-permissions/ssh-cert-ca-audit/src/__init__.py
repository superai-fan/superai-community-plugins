"""SuperAI SSH Certificate & CA Policy Auditor plugin package."""

from .ssh_cert_ca_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
