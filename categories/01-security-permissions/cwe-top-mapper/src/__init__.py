"""SuperAI CWE Hierarchy Mapper & Deduplicator plugin package."""

from .cwe_top_mapper import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
