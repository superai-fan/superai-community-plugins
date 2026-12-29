"""Public exports for superai-svg-heatmap-grid."""

from .svg_heatmap_grid import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_activity_stats,
    handle_tool_call,
    render_calendar_heatmap_svg,
    render_matrix_heatmap_svg,
    summarize_matrix_hotspots,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_activity_stats",
    "handle_tool_call",
    "render_calendar_heatmap_svg",
    "render_matrix_heatmap_svg",
    "summarize_matrix_hotspots",
]
