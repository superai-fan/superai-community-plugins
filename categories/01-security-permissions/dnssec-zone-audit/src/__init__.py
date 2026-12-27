"""SuperAI DNS Zonefile & DNSSEC Auditor plugin package."""

from .dnssec_zone_audit import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
