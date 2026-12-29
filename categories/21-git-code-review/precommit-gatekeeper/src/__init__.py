"""SuperAI plugin package for precommit-gatekeeper."""

from .precommit_gatekeeper import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
