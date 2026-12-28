"""SuperAI Markdown Link & TOC Linter plugin package."""

from .markdown_link_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
