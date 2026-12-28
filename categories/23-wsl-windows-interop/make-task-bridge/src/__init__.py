"""Makefile / Justfile Cross-OS Portability Linter package exports."""

from .make_task_bridge import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_makefile,
    check_var_references,
    extract_target_graph,
    handle_tool_call,
    render_phony_help,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_makefile",
    "check_var_references",
    "extract_target_graph",
    "handle_tool_call",
    "render_phony_help",
]
