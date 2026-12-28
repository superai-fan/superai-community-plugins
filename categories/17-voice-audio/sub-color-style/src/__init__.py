"""SuperAI plugin exports for sub-color-style."""

from .sub_color_style import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_subtitle_contrast,
    export_ass_style_line,
    export_vtt_cue_css,
    handle_tool_call,
    recommend_accessible_style,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_subtitle_contrast",
    "export_ass_style_line",
    "export_vtt_cue_css",
    "handle_tool_call",
    "recommend_accessible_style",
]
