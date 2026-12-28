"""SuperAI ETL Column Lineage Analyzer plugin package."""

from .etl_lineage_graph import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
