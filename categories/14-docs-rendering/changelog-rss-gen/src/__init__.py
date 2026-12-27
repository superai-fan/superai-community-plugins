"""Keep-a-Changelog to Atom/JSON Feed Engine plugin package."""

from .changelog_rss_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    parse_changelog_releases,
    render_atom_feed,
    render_json_feed,
    summarize_changelog_stats,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "parse_changelog_releases",
    "render_atom_feed",
    "render_json_feed",
    "summarize_changelog_stats",
]
