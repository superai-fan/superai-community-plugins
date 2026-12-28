"""Pure-Python SRT/VTT Multi-Speaker Talk-Time Analytics plugin."""

from .srt_speaker_stat import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_speaker_talk_time,
    build_turn_matrix,
    find_longest_monologues,
    handle_tool_call,
    render_speaker_report_md,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_speaker_talk_time",
    "build_turn_matrix",
    "find_longest_monologues",
    "handle_tool_call",
    "render_speaker_report_md",
]
