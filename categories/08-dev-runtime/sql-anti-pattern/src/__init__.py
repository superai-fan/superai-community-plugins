"""SuperAI SQL Query Anti-Pattern Linter plugin package."""

from .sql_anti_pattern import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
