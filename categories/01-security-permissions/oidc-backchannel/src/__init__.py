"""SuperAI plugin package exports for oidc-backchannel."""

from .oidc_backchannel import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
