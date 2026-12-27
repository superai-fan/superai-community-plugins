"""Public exports for the css-dark-audit plugin."""

from .css_dark_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dark_css,
    check_contrast_pair,
    extract_dark_blocks,
    handle_tool_call,
    main,
    suggest_dark_fixes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_dark_css",
    "check_contrast_pair",
    "extract_dark_blocks",
    "handle_tool_call",
    "main",
    "suggest_dark_fixes",
]
