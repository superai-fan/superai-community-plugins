"""SuperAI Build Cache Hit-Rate Auditor plugin package."""

from .build_cache_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
