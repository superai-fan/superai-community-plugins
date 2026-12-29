"""Public exports for superai-ui-spacing-audit."""

from .ui_spacing_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_spacing_histogram,
    handle_tool_call,
    rewrite_css_spacing,
    scan_css_spacing,
    suggest_spacing_tokens,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_spacing_histogram",
    "handle_tool_call",
    "rewrite_css_spacing",
    "scan_css_spacing",
    "suggest_spacing_tokens",
]
