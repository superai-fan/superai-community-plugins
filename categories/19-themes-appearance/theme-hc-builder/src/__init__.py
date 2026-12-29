"""Public package exports for superai-theme-hc-builder."""

from .theme_hc_builder import (
    DEFAULT_BRAND_TOKENS,
    PLUGIN_ID,
    SYSTEM_COLOR_MAP,
    TOOL_SPEC,
    audit_forced_colors_css,
    build_hc_theme,
    emit_forced_colors_css,
    export_hc_stylesheet,
    handle_tool_call,
)

__all__ = [
    "DEFAULT_BRAND_TOKENS",
    "PLUGIN_ID",
    "SYSTEM_COLOR_MAP",
    "TOOL_SPEC",
    "audit_forced_colors_css",
    "build_hc_theme",
    "emit_forced_colors_css",
    "export_hc_stylesheet",
    "handle_tool_call",
]
