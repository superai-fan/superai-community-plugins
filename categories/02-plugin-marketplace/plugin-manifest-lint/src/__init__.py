"""SuperAI Plugin Manifest Linter plugin package."""

from .plugin_manifest_lint import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
