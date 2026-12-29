"""SuperAI plugin package exports for sql-view-lineage."""

from .sql_view_lineage import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
