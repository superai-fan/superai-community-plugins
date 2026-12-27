"""SuperAI DAG Critical Path Analyzer plugin package."""

from .dag_critical_path import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
