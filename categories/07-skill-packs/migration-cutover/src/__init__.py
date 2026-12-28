"""SuperAI Migration Cutover Playbook Skill plugin package."""

from .migration_cutover import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
