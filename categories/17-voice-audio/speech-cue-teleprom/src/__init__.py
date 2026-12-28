"""SuperAI plugin exports for speech-cue-teleprom."""

from .speech_cue_teleprom import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_script_pacing,
    build_teleprompter_cues,
    export_teleprompter_html,
    fit_script_to_duration,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_script_pacing",
    "build_teleprompter_cues",
    "export_teleprompter_html",
    "fit_script_to_duration",
    "handle_tool_call",
]
