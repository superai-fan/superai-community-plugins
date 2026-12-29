"""SuperAI CVSS v3.1 & EPSS Triage Calculator plugin package."""

from .threat_cvss_calc import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
