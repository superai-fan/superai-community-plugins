"""SuperAI plugin exports for audio-lrc-to-ass."""

from .audio_lrc_to_ass import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_ass_script,
    convert_lrc_to_ass,
    convert_srt_to_ass,
    handle_tool_call,
    list_ass_presets,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_ass_script",
    "convert_lrc_to_ass",
    "convert_srt_to_ass",
    "handle_tool_call",
    "list_ass_presets",
]
