"""Public exports for superai-skeleton-svg-gen."""

from .skeleton_svg_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    compose_custom_skeleton,
    generate_skeleton_css,
    generate_skeleton_svg,
    handle_tool_call,
    render_skeleton_preview_html,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compose_custom_skeleton",
    "generate_skeleton_css",
    "generate_skeleton_svg",
    "handle_tool_call",
    "render_skeleton_preview_html",
]
