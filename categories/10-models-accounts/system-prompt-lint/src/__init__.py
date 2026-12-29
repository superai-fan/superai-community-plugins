"""SuperAI System Prompt Quality Linter plugin package."""

from .system_prompt_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
