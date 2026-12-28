"""OAuth JWT Inspector plugin package exports."""

from .oauth_jwt_inspector import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
