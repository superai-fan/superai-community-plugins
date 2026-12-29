"""SuperAI Podcast RSS Feed Auditor plugin package."""

from .rss_podcast_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
