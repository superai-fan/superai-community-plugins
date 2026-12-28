"""Public exports for superai-md-footnotes-to-end."""

from .md_footnotes_to_end import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_citations,
    endnotes_to_inline,
    format_bibliography,
    handle_tool_call,
    inline_to_endnotes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_citations",
    "endnotes_to_inline",
    "format_bibliography",
    "handle_tool_call",
    "inline_to_endnotes",
]
