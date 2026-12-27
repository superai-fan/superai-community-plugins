"""Repo Binary vs Text & EOL Policy Auditor package exports."""

from .cross_os_newline import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_eol_samples,
    detect_binary_policy_mismatch,
    handle_tool_call,
    normalize_eol_content,
    summarize_repo_eol_health,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_eol_samples",
    "detect_binary_policy_mismatch",
    "handle_tool_call",
    "normalize_eol_content",
    "summarize_repo_eol_health",
]
