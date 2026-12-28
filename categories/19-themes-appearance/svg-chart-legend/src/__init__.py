"""Public exports for the svg-chart-legend plugin."""

from .svg_chart_legend import (
    PLUGIN_ID,
    TOOL_SPEC,
    assign_distinct_markers,
    audit_legend_accessibility,
    handle_tool_call,
    main,
    render_html_legend,
    render_svg_legend,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "assign_distinct_markers",
    "audit_legend_accessibility",
    "handle_tool_call",
    "main",
    "render_html_legend",
    "render_svg_legend",
]
