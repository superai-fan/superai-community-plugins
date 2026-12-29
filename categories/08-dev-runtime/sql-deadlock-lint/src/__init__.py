"""SuperAI plugin package exports for sql-deadlock-lint."""

from .sql_deadlock_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
