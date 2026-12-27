"""Public exports for the css-media-audit plugin."""

from .css_media_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_preference_media,
    check_motion_guards,
    extract_media_queries,
    generate_media_snippets,
    handle_tool_call,
    main,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_preference_media",
    "check_motion_guards",
    "extract_media_queries",
    "generate_media_snippets",
    "handle_tool_call",
    "main",
]
