"""SuperAI Defensive Boundary Fuzz Vectors plugin package."""

from .input_fuzz_vectors import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
