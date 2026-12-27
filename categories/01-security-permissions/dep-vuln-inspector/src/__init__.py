"""SuperAI Dependency Vulnerability Inspector plugin package."""

from .dep_vuln_inspector import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
