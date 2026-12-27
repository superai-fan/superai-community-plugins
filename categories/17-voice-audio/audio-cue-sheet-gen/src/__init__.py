"""SuperAI plugin exports for audio-cue-sheet-gen."""

from .audio_cue_sheet_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_chapter_timeline,
    convert_chapters,
    generate_cue_sheet,
    handle_tool_call,
    parse_and_validate_cue,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_chapter_timeline",
    "convert_chapters",
    "generate_cue_sheet",
    "handle_tool_call",
    "parse_and_validate_cue",
]
