"""SuperAI Transcript QA Evaluator plugin package."""

from .transcript_qa_eval import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
