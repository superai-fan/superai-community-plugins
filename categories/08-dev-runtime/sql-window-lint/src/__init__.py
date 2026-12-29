"""SuperAI SQL Window Function Linter plugin package."""

from .sql_window_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
