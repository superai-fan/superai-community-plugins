"""SuperAI Feature Flag Rollout Evaluator plugin package."""

from .feature_flag_eval import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
