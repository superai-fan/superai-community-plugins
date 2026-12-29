"""SuperAI plugin package for win-wsl-shell-qa."""

from .win_wsl_shell_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_env_exports,
    diff_env_export_maps,
    handle_tool_call,
    lint_raw_export_lines,
    main,
    render_safe_exports,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_env_exports",
    "diff_env_export_maps",
    "handle_tool_call",
    "lint_raw_export_lines",
    "main",
    "render_safe_exports",
]
