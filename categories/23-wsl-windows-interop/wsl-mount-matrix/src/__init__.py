"""Cross-OS Volume, Bind & Symlink Policy Map package exports."""

from .wsl_mount_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_mount_table,
    detect_target_overlaps,
    handle_tool_call,
    render_policy_matrix,
    score_policy_posture,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_mount_table",
    "detect_target_overlaps",
    "handle_tool_call",
    "render_policy_matrix",
    "score_policy_posture",
]
