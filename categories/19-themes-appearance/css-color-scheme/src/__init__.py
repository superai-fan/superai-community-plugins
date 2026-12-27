"""Public exports for the css-color-scheme plugin."""

from .css_color_scheme import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_dual_theme_parity,
    build_theme_toggle_css,
    compile_light_dark_css,
    convert_legacy_vars_to_light_dark,
    handle_tool_call,
    main,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_dual_theme_parity",
    "build_theme_toggle_css",
    "compile_light_dark_css",
    "convert_legacy_vars_to_light_dark",
    "handle_tool_call",
    "main",
]
