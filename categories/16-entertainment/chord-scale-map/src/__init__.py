"""SuperAI Scale-to-Chord Compatibility & Mode Finder plugin package."""

from .chord_scale_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_avoid_notes,
    build_scale,
    find_shared_scales,
    handle_tool_call,
    match_scales_for_chord,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "match_scales_for_chord",
    "build_scale",
    "find_shared_scales",
    "analyze_avoid_notes",
    "handle_tool_call",
]
