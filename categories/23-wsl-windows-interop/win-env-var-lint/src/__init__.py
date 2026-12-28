"""Cross-OS Shell Variable Expansion Auditor package exports."""

from .win_env_var_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_var_expansions,
    check_declared_vars,
    convert_var_syntax,
    extract_referenced_vars,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_var_expansions",
    "check_declared_vars",
    "convert_var_syntax",
    "extract_referenced_vars",
    "handle_tool_call",
]
