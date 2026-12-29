"""LLM Defense Coverage Scorecard plugin package."""

from .prompt_inject_vec import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
