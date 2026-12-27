"""Pure-Python Multi-Show Podcast Feed Aggregator & QA plugin."""

from .podcast_rss_merge import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_enclosure_links,
    dedupe_feed_episodes,
    handle_tool_call,
    merge_podcast_feeds,
    summarize_multi_feed_stats,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_enclosure_links",
    "dedupe_feed_episodes",
    "handle_tool_call",
    "merge_podcast_feeds",
    "summarize_multi_feed_stats",
]
