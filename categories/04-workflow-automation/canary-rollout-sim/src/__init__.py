"""SuperAI Canary Rollout Guardrail Simulator plugin package."""

from .canary_rollout_sim import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
