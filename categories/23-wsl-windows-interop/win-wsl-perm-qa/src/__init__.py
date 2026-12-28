"""SuperAI plugin package for win-wsl-perm-qa."""

from .win_wsl_perm_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_automount_options,
    audit_mode_manifest,
    compute_effective_modes,
    handle_tool_call,
    main,
    recommend_automount_snippet,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_automount_options",
    "audit_mode_manifest",
    "compute_effective_modes",
    "handle_tool_call",
    "main",
    "recommend_automount_snippet",
]
