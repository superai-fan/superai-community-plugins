"""SuperAI plugin exports for subtitle-read-qa."""

from .subtitle_read_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_subtitle_readability,
    handle_tool_call,
    rebalance_subtitle_lines,
    snap_to_shot_boundaries,
    summarize_reading_profile,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_subtitle_readability",
    "handle_tool_call",
    "rebalance_subtitle_lines",
    "snap_to_shot_boundaries",
    "summarize_reading_profile",
]
