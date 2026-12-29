"""SuperAI SQL Parameterization & Injection Guard plugin package."""

from .sql_inject_guard import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
