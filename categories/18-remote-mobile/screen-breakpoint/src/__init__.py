"""Public exports for the screen-breakpoint plugin."""

from .screen_breakpoint import (
    PLUGIN_ID,
    TOOL_SPEC,
    classify_viewport_breakpoint,
    compute_dpr_asset_matrix,
    generate_css_media_queries,
    handle_tool_call,
    list_device_viewports,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "list_device_viewports",
    "classify_viewport_breakpoint",
    "compute_dpr_asset_matrix",
    "generate_css_media_queries",
]
