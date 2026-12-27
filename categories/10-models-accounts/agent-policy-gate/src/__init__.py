"""SuperAI Agent Tool Policy Firewall plugin package."""

from .agent_policy_gate import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
