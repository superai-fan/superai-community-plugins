"""SuperAI DLQ Failure Triage & Replay Planner plugin package."""

from .deadletter_triage import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
