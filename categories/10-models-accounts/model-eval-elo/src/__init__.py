"""SuperAI Model Elo Leaderboard Engine plugin package."""

from .model_eval_elo import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
