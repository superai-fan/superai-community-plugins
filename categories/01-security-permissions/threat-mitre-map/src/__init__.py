"""SuperAI MITRE ATT&CK Coverage Mapper plugin package."""

from .threat_mitre_map import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
