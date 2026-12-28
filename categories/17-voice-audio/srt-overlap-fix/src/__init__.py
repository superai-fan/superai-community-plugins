"""Pure-Python Subtitle Timestamp Overlap & Gap Fixer plugin."""

from .srt_overlap_fix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_subtitle_overlaps,
    diff_subtitle_timings,
    fix_subtitle_timings,
    handle_tool_call,
    snap_micro_gaps,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_subtitle_overlaps",
    "diff_subtitle_timings",
    "fix_subtitle_timings",
    "handle_tool_call",
    "snap_micro_gaps",
]
