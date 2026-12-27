"""Public exports for superai-doc-glossary-diff."""

from .doc_glossary_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_term_renames,
    diff_glossaries,
    handle_tool_call,
    parse_glossary_markdown,
    render_glossary_changelog,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "detect_term_renames",
    "diff_glossaries",
    "handle_tool_call",
    "parse_glossary_markdown",
    "render_glossary_changelog",
]
