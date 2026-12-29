"""SuperAI plugin package for ssh-config-auditor."""

from .ssh_config_auditor import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
