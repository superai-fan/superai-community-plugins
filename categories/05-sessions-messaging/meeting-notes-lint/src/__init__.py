"""SuperAI Meeting Notes Linter plugin package."""

from .meeting_notes_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
