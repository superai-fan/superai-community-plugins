"""Cross-Shell Alias & Function Portability Kit package exports."""

from .shell_alias_port import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_aliases,
    diff_alias_sets,
    handle_tool_call,
    parse_posix_aliases,
    render_shell_aliases,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_aliases",
    "diff_alias_sets",
    "handle_tool_call",
    "parse_posix_aliases",
    "render_shell_aliases",
]
