"""SuperAI plugin package for docker-compose-board."""

from .docker_compose_board import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
