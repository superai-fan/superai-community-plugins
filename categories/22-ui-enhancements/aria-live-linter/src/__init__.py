"""Public exports for superai-aria-live-linter."""

from .aria_live_linter import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_live_regions,
    extract_live_regions,
    handle_tool_call,
    recommend_live_region_attrs,
    render_live_region_snippet,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_live_regions",
    "extract_live_regions",
    "handle_tool_call",
    "recommend_live_region_attrs",
    "render_live_region_snippet",
]
