"""SuperAI Dependency & Isolation Checker plugin package."""

from .dep_isolation_check import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
