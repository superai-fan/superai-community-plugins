"""SuperAI plugin package for win-wsl-git-cfg."""

from .win_wsl_git_cfg import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_gitconfig_snapshot,
    compare_win_wsl_gitconfigs,
    generate_recommended_gitconfig,
    handle_tool_call,
    main,
    parse_gitconfig_ini,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_gitconfig_snapshot",
    "compare_win_wsl_gitconfigs",
    "generate_recommended_gitconfig",
    "handle_tool_call",
    "main",
    "parse_gitconfig_ini",
]
