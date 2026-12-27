"""SuperAI Melody-to-Chord & Roman-Numeral Analyzer plugin package."""

from .chord_prog_roman import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_progression,
    detect_cadences_and_modulations,
    handle_tool_call,
    harmonize_melody,
    suggest_reharmonization,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_progression",
    "detect_cadences_and_modulations",
    "harmonize_melody",
    "suggest_reharmonization",
    "handle_tool_call",
]
