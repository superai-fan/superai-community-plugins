"""Pure-Python WebVTT Chapter Track & Cue-Overlap Linter plugin."""

from .audio_chapter_vtt import (
    PLUGIN_ID,
    TOOL_SPEC,
    compile_chapters_vtt,
    handle_tool_call,
    lint_chapter_track,
    normalize_chapter_timeline,
    parse_chapters_vtt,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compile_chapters_vtt",
    "handle_tool_call",
    "lint_chapter_track",
    "normalize_chapter_timeline",
    "parse_chapters_vtt",
]
