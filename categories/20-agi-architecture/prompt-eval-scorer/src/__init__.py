"""SuperAI plugin package for prompt-eval-scorer."""

from .prompt_eval_scorer import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
