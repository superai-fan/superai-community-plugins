"""SuperAI Password Strength & KDF Policy Auditor plugin package."""

from .hash_pwd_policy import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
