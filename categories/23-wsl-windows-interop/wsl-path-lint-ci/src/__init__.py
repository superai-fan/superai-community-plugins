"""Cross-OS CI Script Path & Quote Auditor package exports."""

from .wsl_path_lint_ci import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_ci_jobs,
    audit_ci_script,
    check_path_literals,
    handle_tool_call,
    suggest_ci_fixes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_ci_jobs",
    "audit_ci_script",
    "check_path_literals",
    "handle_tool_call",
    "suggest_ci_fixes",
]
