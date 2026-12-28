"""Public exports for the mobile-form-kb plugin."""

from .mobile_form_kb import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_form_fields,
    audit_html_inputs,
    handle_tool_call,
    render_mobile_form_html,
    suggest_field_attributes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "audit_form_fields",
    "audit_html_inputs",
    "suggest_field_attributes",
    "render_mobile_form_html",
]
