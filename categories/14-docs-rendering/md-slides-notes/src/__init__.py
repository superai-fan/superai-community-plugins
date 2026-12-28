"""Public exports for superai-md-slides-notes."""

from .md_slides_notes import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_talk_schedule,
    handle_tool_call,
    parse_slide_notes,
    render_presenter_html,
    render_presenter_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_talk_schedule",
    "handle_tool_call",
    "parse_slide_notes",
    "render_presenter_html",
    "render_presenter_markdown",
]
