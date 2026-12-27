"""SuperAI Makefile Dependency Graph Linter plugin package."""

from .makefile_graph_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
