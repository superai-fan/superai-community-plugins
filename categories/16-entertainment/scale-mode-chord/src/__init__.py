"""Public package exports for scale-mode-chord."""

from .scale_mode_chord import (
    PLUGIN_ID,
    TOOL_SPEC,
    get_borrowed_chords,
    get_tritone_substitution,
    handle_tool_call,
    list_secondary_dominants,
    suggest_reharmonization,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "get_borrowed_chords",
    "get_tritone_substitution",
    "handle_tool_call",
    "list_secondary_dominants",
    "suggest_reharmonization",
]
