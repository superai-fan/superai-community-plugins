"""Pure-SVG Data Report Chart Engine plugin package."""

from .report_chart_svg import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    render_bar_chart,
    render_donut_chart,
    render_line_area_chart,
    render_scatter_chart,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "render_bar_chart",
    "render_donut_chart",
    "render_line_area_chart",
    "render_scatter_chart",
]
