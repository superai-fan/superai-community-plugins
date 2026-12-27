"""Public exports for the css-type-contrast plugin."""

from .css_type_contrast import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_css_typography,
    audit_type_roles,
    check_wcag_text_rule,
    handle_tool_call,
    main,
    suggest_type_pairings,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_css_typography",
    "audit_type_roles",
    "check_wcag_text_rule",
    "handle_tool_call",
    "main",
    "suggest_type_pairings",
]
