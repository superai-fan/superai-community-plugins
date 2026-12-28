"""Markdown Internal Link & Anchor Doctor plugin package."""

from .md_link_doctor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_doc_links,
    extract_doc_anchors,
    find_orphan_docs,
    handle_tool_call,
    suggest_link_fixes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_doc_links",
    "extract_doc_anchors",
    "find_orphan_docs",
    "handle_tool_call",
    "suggest_link_fixes",
]
