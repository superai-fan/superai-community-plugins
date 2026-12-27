"""Stale TODO, FIXME & Comment-Ratio Auditor plugin exports."""

from .code_comment_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_todo_markers,
    detect_commented_out_code,
    handle_tool_call,
    measure_comment_ratio,
    render_comment_qa_report,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_todo_markers",
    "detect_commented_out_code",
    "handle_tool_call",
    "measure_comment_ratio",
    "render_comment_qa_report",
]
