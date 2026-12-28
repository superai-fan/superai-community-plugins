"""Pure-Python Over-Fragmented Subtitle Cue Consolidator plugin."""

from .srt_merge_lines import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_consolidation_stats,
    detect_fragmented_cues,
    handle_tool_call,
    merge_short_cues,
    smooth_cue_pauses,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_consolidation_stats",
    "detect_fragmented_cues",
    "handle_tool_call",
    "merge_short_cues",
    "smooth_cue_pauses",
]
