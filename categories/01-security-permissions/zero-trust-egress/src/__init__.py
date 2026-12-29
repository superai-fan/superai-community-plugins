"""SuperAI Zero-Trust Egress Policy Auditor plugin package."""

from .zero_trust_egress import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
