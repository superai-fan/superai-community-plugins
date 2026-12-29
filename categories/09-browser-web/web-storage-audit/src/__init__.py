"""SuperAI Web Storage Quota & Hygiene Auditor plugin package."""

from .web_storage_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
