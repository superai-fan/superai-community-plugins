"""SuperAI plugin exports for voice-breath-guide."""

from .voice_breath_guide import (
    PLUGIN_ID,
    TOOL_SPEC,
    annotate_breath_marks,
    audit_vocal_stamina,
    build_narration_guide,
    detect_tongue_twisters,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "annotate_breath_marks",
    "audit_vocal_stamina",
    "build_narration_guide",
    "detect_tongue_twisters",
    "handle_tool_call",
]
