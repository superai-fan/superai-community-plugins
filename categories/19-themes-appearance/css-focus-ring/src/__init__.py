"""Public exports for the css-focus-ring plugin."""

from .css_focus_ring import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_focus_contrast,
    derive_focus_pair,
    export_focus_tokens,
    generate_focus_ring_css,
    handle_tool_call,
    main,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_focus_contrast",
    "derive_focus_pair",
    "export_focus_tokens",
    "generate_focus_ring_css",
    "handle_tool_call",
    "main",
]
