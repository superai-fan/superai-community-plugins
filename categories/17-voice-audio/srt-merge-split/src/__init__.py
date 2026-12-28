"""SuperAI plugin exports for srt-merge-split."""

from .srt_merge_split import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    merge_subtitle_parts,
    shift_subtitle_timestamps,
    split_subtitles_at_markers,
    split_subtitles_by_duration,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "merge_subtitle_parts",
    "shift_subtitle_timestamps",
    "split_subtitles_at_markers",
    "split_subtitles_by_duration",
]
