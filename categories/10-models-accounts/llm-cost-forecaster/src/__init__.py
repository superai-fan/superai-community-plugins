"""SuperAI LLM Spend Forecaster plugin package."""

from .llm_cost_forecaster import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
