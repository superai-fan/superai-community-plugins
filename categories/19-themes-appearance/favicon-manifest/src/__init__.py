"""Public package exports for superai-favicon-manifest."""

from .favicon_manifest import (
    PLUGIN_ID,
    REQUIRED_ICON_SIZES,
    TOOL_SPEC,
    audit_head_tags,
    audit_icon_inventory,
    check_maskable_safezone,
    generate_head_snippet,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "REQUIRED_ICON_SIZES",
    "TOOL_SPEC",
    "audit_head_tags",
    "audit_icon_inventory",
    "check_maskable_safezone",
    "generate_head_snippet",
    "handle_tool_call",
]
