"""SuperAI Dependency Graph Cycle Detector plugin package."""

from .dep_graph_cycles import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
