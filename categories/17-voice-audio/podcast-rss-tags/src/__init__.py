"""Pure-Python Apple/Spotify Podcast Namespace Tag QA plugin."""

from .podcast_rss_tags import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_podcast_rss_tags,
    extract_namespace_summary,
    handle_tool_call,
    score_podcast20_adoption,
    validate_itunes_categories,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_podcast_rss_tags",
    "extract_namespace_summary",
    "handle_tool_call",
    "score_podcast20_adoption",
    "validate_itunes_categories",
]
