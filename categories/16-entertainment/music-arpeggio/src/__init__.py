"""SuperAI Chord Arpeggio Pattern & Voicing Lab plugin package."""

from .music_arpeggio import (
    PLUGIN_ID,
    TOOL_SPEC,
    expand_chord_arpeggio,
    export_progression_abc,
    handle_tool_call,
    list_patterns,
    voice_lead_progression,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "list_patterns",
    "expand_chord_arpeggio",
    "voice_lead_progression",
    "export_progression_abc",
    "handle_tool_call",
]
