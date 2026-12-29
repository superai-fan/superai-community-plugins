"""Cross-OS Mount & DrvFs Policy Auditor package exports."""

from .wsl_mount_auditor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_mount_options,
    handle_tool_call,
    parse_fstab_text,
    render_mount_templates,
    simulate_effective_perms,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_mount_options",
    "handle_tool_call",
    "parse_fstab_text",
    "render_mount_templates",
    "simulate_effective_perms",
]
