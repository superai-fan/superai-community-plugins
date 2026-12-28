"""Public exports for the svg-color-recolor plugin."""

from .svg_color_recolor import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_svg_colors,
    generate_theme_variants,
    handle_tool_call,
    lint_svg_hardcoded_colors,
    main,
    recolor_svg,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "extract_svg_colors",
    "generate_theme_variants",
    "handle_tool_call",
    "lint_svg_hardcoded_colors",
    "main",
    "recolor_svg",
]
