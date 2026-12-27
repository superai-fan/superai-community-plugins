"""SuperAI plugin package for context-cite-pack."""

from .context_cite_pack import (
    PLUGIN_ID,
    TOOL_SPEC,
    dedup_overlapping_spans,
    handle_tool_call,
    pack_cited_context,
    resolve_citation_map,
    strip_boilerplate,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "dedup_overlapping_spans",
    "handle_tool_call",
    "pack_cited_context",
    "resolve_citation_map",
    "strip_boilerplate",
]
