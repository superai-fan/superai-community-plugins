"""SuperAI Few-Shot Exemplar Selector plugin package."""

from .fewshot_exemplar_sel import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
