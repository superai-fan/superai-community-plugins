"""SuperAI plugin exports for bilingual-sub-align."""

from .bilingual_sub_align import (
    PLUGIN_ID,
    TOOL_SPEC,
    align_subtitles,
    audit_subtitles,
    format_ass,
    format_srt,
    format_vtt,
    handle_tool_call,
    merge_bilingual_subtitles,
    parse_subtitles,
    rescale_subtitles,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "align_subtitles",
    "audit_subtitles",
    "format_ass",
    "format_srt",
    "format_vtt",
    "handle_tool_call",
    "merge_bilingual_subtitles",
    "parse_subtitles",
    "rescale_subtitles",
]
