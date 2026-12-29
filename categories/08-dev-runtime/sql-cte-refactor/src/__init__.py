"""SuperAI SQL CTE Readability Refactorer plugin package."""

from .sql_cte_refactor import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
