"""SuperAI CSV Dialect & Schema Inferer plugin package."""

from .csv_schema_infer import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
