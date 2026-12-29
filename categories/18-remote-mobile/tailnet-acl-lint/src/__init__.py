"""SuperAI plugin package for tailnet-acl-lint."""

from .tailnet_acl_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
