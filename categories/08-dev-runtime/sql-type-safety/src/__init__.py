"""SuperAI plugin package exports for sql-type-safety."""

from .sql_type_safety import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
