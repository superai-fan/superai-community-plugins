"""SuperAI Declarative Policy Engine (Rego-Lite) plugin package."""

from .policy_rego_lite import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
