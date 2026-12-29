"""SuperAI SCIM 2.0 Provisioning Differ plugin package."""

from .scim_user_diff import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
