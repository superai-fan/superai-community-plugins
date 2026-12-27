"""Public exports for superai-aria-form-errors."""

from .aria_form_errors import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_error_summary,
    audit_form_error_wiring,
    generate_form_error_report,
    handle_tool_call,
    render_error_summary_html,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_error_summary",
    "audit_form_error_wiring",
    "generate_form_error_report",
    "handle_tool_call",
    "render_error_summary_html",
]
