"""SuperAI plugin package for wsl-tool-shim-qa."""

from .wsl_tool_shim_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_shim_order,
    detect_shim_issues,
    handle_tool_call,
    main,
    resolve_command_winners,
    suggest_path_reorder,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_shim_order",
    "detect_shim_issues",
    "handle_tool_call",
    "main",
    "resolve_command_winners",
    "suggest_path_reorder",
]
