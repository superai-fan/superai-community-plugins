"""Public exports for superai-palette-wcag-html."""

from .palette_wcag_html import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_spec_contrast,
    build_swatch_spec,
    convert_color_formats,
    handle_tool_call,
    render_palette_spec_html,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_spec_contrast",
    "build_swatch_spec",
    "convert_color_formats",
    "handle_tool_call",
    "render_palette_spec_html",
]
