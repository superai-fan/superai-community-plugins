"""SuperAI SQL Upsert & Merge Linter plugin package."""

from .sql_merge_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
