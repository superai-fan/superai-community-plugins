"""Multi-Source Feed Deduper & Priority Rank plugin exports."""

from .digest_dedup_rank import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_ranked_digest,
    canonicalize_url,
    dedup_feed_items,
    handle_tool_call,
    main,
    rank_feed_items,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "canonicalize_url",
    "dedup_feed_items",
    "rank_feed_items",
    "build_ranked_digest",
    "handle_tool_call",
    "main",
]
