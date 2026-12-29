"""Web Table Extract plugin package exports."""

from .web_table_extract import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
