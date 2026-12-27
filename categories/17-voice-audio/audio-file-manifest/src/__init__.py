"""SuperAI plugin exports for audio-file-manifest."""

from .audio_file_manifest import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_publish_schedule,
    audit_season_manifest,
    handle_tool_call,
    lint_audio_filenames,
    validate_cover_art_specs,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_publish_schedule",
    "audit_season_manifest",
    "handle_tool_call",
    "lint_audio_filenames",
    "validate_cover_art_specs",
]
