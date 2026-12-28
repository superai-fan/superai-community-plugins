"""Public package exports for superai-dark-mode-mapper."""

from .dark_mode_mapper import (
    DEFAULT_LIGHT_PALETTE,
    ELEVATION_STYLES,
    PLUGIN_ID,
    TOOL_SPEC,
    audit_elevation_contrast,
    export_dual_theme_css,
    generate_elevation_ramp,
    handle_tool_call,
    map_light_to_dark,
)

__all__ = [
    "DEFAULT_LIGHT_PALETTE",
    "ELEVATION_STYLES",
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_elevation_contrast",
    "export_dual_theme_css",
    "generate_elevation_ramp",
    "handle_tool_call",
    "map_light_to_dark",
]
