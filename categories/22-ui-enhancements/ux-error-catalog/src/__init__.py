"""Public exports for superai-ux-error-catalog."""

from .ux_error_catalog import (
    DEFAULT_CATALOG,
    PLUGIN_ID,
    TOOL_SPEC,
    audit_error_catalog,
    export_error_matrix_md,
    handle_tool_call,
    render_error_catalog_html,
    resolve_error_state,
)

__all__ = [
    "DEFAULT_CATALOG",
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_error_catalog",
    "export_error_matrix_md",
    "handle_tool_call",
    "render_error_catalog_html",
    "resolve_error_state",
]
