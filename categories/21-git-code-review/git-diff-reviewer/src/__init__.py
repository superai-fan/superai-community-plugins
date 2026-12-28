"""SuperAI plugin package for git-diff-reviewer."""

from .git_diff_reviewer import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
