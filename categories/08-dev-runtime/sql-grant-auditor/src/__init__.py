"""SuperAI plugin package exports for sql-grant-auditor."""

from .sql_grant_auditor import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
