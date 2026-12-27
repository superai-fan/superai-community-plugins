"""SuperAI Bot Slash-Command Linter plugin package."""

from .chat_bot_cmd_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
