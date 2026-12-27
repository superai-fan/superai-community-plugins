"""Multi-Source ICS Feed Merger & Deduper plugin exports."""

from .calendar_ics_merge import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_merged_overlaps,
    expand_simple_recurrences,
    handle_tool_call,
    main,
    merge_ics_feeds,
    parse_ics_feed,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "parse_ics_feed",
    "merge_ics_feeds",
    "detect_merged_overlaps",
    "expand_simple_recurrences",
    "handle_tool_call",
    "main",
]
