"""Markdown Footnote, Citation & Ref Tidier plugin package."""

from .md_footnote_tidy import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_footnotes,
    build_bibliography,
    convert_inline_to_ref_links,
    handle_tool_call,
    renumber_footnotes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_footnotes",
    "build_bibliography",
    "convert_inline_to_ref_links",
    "handle_tool_call",
    "renumber_footnotes",
]
