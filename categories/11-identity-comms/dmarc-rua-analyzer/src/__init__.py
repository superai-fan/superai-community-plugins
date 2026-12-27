"""SuperAI DMARC RUA Report Analyzer plugin package."""

from .dmarc_rua_analyzer import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
