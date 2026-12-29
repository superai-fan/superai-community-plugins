"""SuperAI Wait-For Deadlock Detector plugin package."""

from .saga_deadlock_chk import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
