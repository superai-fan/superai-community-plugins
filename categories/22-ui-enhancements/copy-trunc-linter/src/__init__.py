"""Public exports for superai-copy-trunc-linter."""

from .copy_trunc_linter import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_label_truncation,
    estimate_text_width,
    generate_ellipsis_css,
    handle_tool_call,
    suggest_concise_rewrite,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_label_truncation",
    "estimate_text_width",
    "generate_ellipsis_css",
    "handle_tool_call",
    "suggest_concise_rewrite",
]
