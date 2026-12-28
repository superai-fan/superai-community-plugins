"""Public exports for superai-html-email-inline."""

from .html_email_inline import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_email_compatibility,
    extract_style_rules,
    handle_tool_call,
    inline_email_css,
    strip_email_scripts,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_email_compatibility",
    "extract_style_rules",
    "handle_tool_call",
    "inline_email_css",
    "strip_email_scripts",
]
