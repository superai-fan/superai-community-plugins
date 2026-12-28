"""Pure-Python Bilingual Subtitle Line-Count & Ratio QA plugin."""

from .subtitle_lang_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_bilingual_subtitles,
    build_bilingual_cue_report,
    compute_length_ratio_stats,
    find_untranslated_cues,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_bilingual_subtitles",
    "build_bilingual_cue_report",
    "compute_length_ratio_stats",
    "find_untranslated_cues",
    "handle_tool_call",
]
