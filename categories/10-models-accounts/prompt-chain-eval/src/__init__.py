"""Prompt Chain Evaluator plugin package."""

from .prompt_chain_eval import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
