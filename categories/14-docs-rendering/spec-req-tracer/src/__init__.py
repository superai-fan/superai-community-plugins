"""PRD-to-Test Requirement Traceability Matrix plugin package."""

from .spec_req_tracer import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_trace_gaps,
    build_trace_matrix,
    handle_tool_call,
    render_matrix_html,
    render_matrix_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_trace_gaps",
    "build_trace_matrix",
    "handle_tool_call",
    "render_matrix_html",
    "render_matrix_markdown",
]
