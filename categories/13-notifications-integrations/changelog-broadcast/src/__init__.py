"""Release Announcement & Multi-Channel Broadcast Builder exports."""

from .changelog_broadcast import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_audience_digests,
    build_rollout_cta_cards,
    handle_tool_call,
    main,
    parse_release_notes,
    split_for_channel,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "parse_release_notes",
    "build_audience_digests",
    "split_for_channel",
    "build_rollout_cta_cards",
    "handle_tool_call",
    "main",
]
