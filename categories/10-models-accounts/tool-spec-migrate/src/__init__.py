"""SuperAI Multi-Vendor Tool Schema Converter plugin package."""

from .tool_spec_migrate import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
