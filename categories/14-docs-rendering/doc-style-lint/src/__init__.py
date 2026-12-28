"""Public exports for superai-doc-style-lint."""

from .doc_style_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    fix_cjk_spacing,
    handle_tool_call,
    lint_doc_style,
    normalize_whitespace,
    render_style_report,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "fix_cjk_spacing",
    "handle_tool_call",
    "lint_doc_style",
    "normalize_whitespace",
    "render_style_report",
]
