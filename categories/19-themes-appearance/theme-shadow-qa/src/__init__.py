"""Public exports for the theme-shadow-qa plugin."""

from .theme_shadow_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_elevation_theme,
    check_surface_separation,
    handle_tool_call,
    main,
    parse_shadow_layers,
    recommend_dark_elevation,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_elevation_theme",
    "check_surface_separation",
    "handle_tool_call",
    "main",
    "parse_shadow_layers",
    "recommend_dark_elevation",
]
