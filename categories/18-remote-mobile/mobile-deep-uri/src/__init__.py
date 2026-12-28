"""SuperAI plugin exports for mobile-deep-uri."""

from .mobile_deep_uri import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_deeplink_uri,
    expand_uri_template,
    handle_tool_call,
    main,
    match_uri_against_template,
    validate_template_catalog,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "expand_uri_template",
    "match_uri_against_template",
    "audit_deeplink_uri",
    "validate_template_catalog",
    "handle_tool_call",
    "main",
]
