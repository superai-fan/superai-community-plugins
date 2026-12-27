"""GNU vs BSD/Windows CLI Flag Portability Linter package exports."""

from .cli_flag_compat import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_portability,
    handle_tool_call,
    lookup_flag_rule,
    matrix_compat_score,
    suggest_rewrites,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_portability",
    "handle_tool_call",
    "lookup_flag_rule",
    "matrix_compat_score",
    "suggest_rewrites",
]
