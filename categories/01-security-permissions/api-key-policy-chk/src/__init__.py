"""SuperAI API Key Lifecycle & Rotation Auditor plugin package."""

from .api_key_policy_chk import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
