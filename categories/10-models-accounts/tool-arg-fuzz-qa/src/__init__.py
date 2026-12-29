"""SuperAI MCP Tool Boundary QA Generator plugin package."""

from .tool_arg_fuzz_qa import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
