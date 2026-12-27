"""code-dep-license package exports."""

from .code_dep_license import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_license_compatibility,
    explain_license_pair,
    handle_tool_call,
    render_license_matrix_md,
    summarize_license_obligations,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "check_license_compatibility",
    "explain_license_pair",
    "summarize_license_obligations",
    "render_license_matrix_md",
]
