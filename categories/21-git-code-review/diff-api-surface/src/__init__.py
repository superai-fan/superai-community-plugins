"""diff-api-surface package exports."""

from .diff_api_surface import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dunder_all,
    diff_api_surfaces,
    extract_api_surface,
    handle_tool_call,
    render_surface_report,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "extract_api_surface",
    "audit_dunder_all",
    "diff_api_surfaces",
    "render_surface_report",
]
