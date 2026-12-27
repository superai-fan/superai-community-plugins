"""SuperAI plugin exports for lrc-karaoke-studio."""

from .lrc_karaoke_studio import (
    PLUGIN_ID,
    TOOL_SPEC,
    export_lrc_subtitles,
    handle_tool_call,
    lint_lrc,
    merge_bilingual_lrc,
    parse_lrc,
    rescale_lrc,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "export_lrc_subtitles",
    "handle_tool_call",
    "lint_lrc",
    "merge_bilingual_lrc",
    "parse_lrc",
    "rescale_lrc",
]
