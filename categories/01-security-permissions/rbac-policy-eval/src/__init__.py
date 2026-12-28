"""SuperAI RBAC/ABAC Policy Evaluator plugin package."""

from .rbac_policy_eval import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
