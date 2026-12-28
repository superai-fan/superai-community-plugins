"""Pure-Python Subtitle Speaker-Label & Hearing-A11y QA plugin."""

from .sub_speaker_tag import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_sdh_subtitles,
    extract_audio_cues,
    extract_speaker_inventory,
    handle_tool_call,
    normalize_speaker_labels,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_sdh_subtitles",
    "extract_audio_cues",
    "extract_speaker_inventory",
    "handle_tool_call",
    "normalize_speaker_labels",
]
