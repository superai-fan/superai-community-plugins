"""Public exports for superai-doc-heading-lint."""

from .doc_heading_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    auto_number_headings,
    extract_heading_outline,
    handle_tool_call,
    lint_headings,
    strip_heading_numbers,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "auto_number_headings",
    "extract_heading_outline",
    "handle_tool_call",
    "lint_headings",
    "strip_heading_numbers",
]
