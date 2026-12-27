"""SuperAI Dockerfile Security Linter plugin package."""

from .dockerfile_sec_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
