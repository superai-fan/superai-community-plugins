"""SuperAI Scale Degree, Cadence & Chord Quiz Lab plugin package."""

from .chord_ear_quiz import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_quiz,
    grade_quiz,
    handle_tool_call,
    identify_cadence,
    identify_chord_inversion,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_quiz",
    "grade_quiz",
    "identify_cadence",
    "identify_chord_inversion",
    "handle_tool_call",
]
