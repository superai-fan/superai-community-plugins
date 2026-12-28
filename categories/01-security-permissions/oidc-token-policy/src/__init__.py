"""SuperAI OIDC Token Policy Auditor plugin package."""

from .oidc_token_policy import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
