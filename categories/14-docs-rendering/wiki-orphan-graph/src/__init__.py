"""Docs Knowledge Graph & Orphan Page Finder plugin package."""

from .wiki_orphan_graph import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_wiki_graph,
    find_orphan_and_dead_ends,
    handle_tool_call,
    rank_pages_pagerank,
    render_sitemap_mermaid,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_wiki_graph",
    "find_orphan_and_dead_ends",
    "handle_tool_call",
    "rank_pages_pagerank",
    "render_sitemap_mermaid",
]
