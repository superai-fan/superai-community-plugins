"""Public package exports for superai-theme-diff-report."""

from .theme_diff_report import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_theme_palettes,
    handle_tool_call,
    measure_color_shift,
    render_diff_html,
    render_diff_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "diff_theme_palettes",
    "handle_tool_call",
    "measure_color_shift",
    "render_diff_html",
    "render_diff_markdown",
]
