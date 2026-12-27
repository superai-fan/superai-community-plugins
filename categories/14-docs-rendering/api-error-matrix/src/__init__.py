"""Public exports for superai-api-error-matrix."""

from .api_error_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_error_coverage,
    build_status_matrix,
    classify_retryability,
    handle_tool_call,
    render_error_matrix_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_error_coverage",
    "build_status_matrix",
    "classify_retryability",
    "handle_tool_call",
    "render_error_matrix_markdown",
]
