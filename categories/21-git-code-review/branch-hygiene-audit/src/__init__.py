"""SuperAI plugin package for branch-hygiene-audit."""

from .branch_hygiene_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
