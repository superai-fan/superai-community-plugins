"""SuperAI plugin package exports for sql-rls-auditor."""

from .sql_rls_auditor import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
