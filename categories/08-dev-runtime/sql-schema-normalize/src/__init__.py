"""SuperAI SQL Schema Normalizer & Advisor plugin package."""

from .sql_schema_normalize import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
