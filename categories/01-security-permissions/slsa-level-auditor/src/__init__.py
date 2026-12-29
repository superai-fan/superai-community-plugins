"""SuperAI plugin package exports for slsa-level-auditor."""

from .slsa_level_auditor import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
