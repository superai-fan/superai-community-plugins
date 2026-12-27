"""SuperAI Container Layer Manifest Differ plugin package."""

from .docker_layer_diff import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
