"""Cross-Shell RC & Startup Profiler Linter package exports."""

from .shell_profile_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_shell_profile,
    detect_duplicate_exports,
    estimate_startup_cost,
    handle_tool_call,
    normalize_profile_text,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_shell_profile",
    "detect_duplicate_exports",
    "estimate_startup_cost",
    "handle_tool_call",
    "normalize_profile_text",
]
