"""Support FAQ & Knowledge-Base Auditor plugin package."""

from .faq_kb_structurer import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_faq_kb,
    build_faq_json_ld,
    handle_tool_call,
    parse_faq_markdown,
    render_faq_accordion_html,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_faq_kb",
    "build_faq_json_ld",
    "handle_tool_call",
    "parse_faq_markdown",
    "render_faq_accordion_html",
]
