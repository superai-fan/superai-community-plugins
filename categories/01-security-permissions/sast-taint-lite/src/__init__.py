"""SuperAI Python AST Taint-Flow Scanner plugin package."""

from .sast_taint_lite import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
