"""Public package exports for superai-svg-sparkline-lab."""

from .svg_sparkline_lab import (
    PLUGIN_ID,
    SPARKLINE_TYPES,
    TOOL_SPEC,
    compute_series_stats,
    handle_tool_call,
    list_sparkline_types,
    render_sparkline_grid_html,
    render_sparkline_svg,
)

__all__ = [
    "PLUGIN_ID",
    "SPARKLINE_TYPES",
    "TOOL_SPEC",
    "compute_series_stats",
    "handle_tool_call",
    "list_sparkline_types",
    "render_sparkline_grid_html",
    "render_sparkline_svg",
]
