"""Public exports for superai-chart-color-audit."""

from .chart_color_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_chart_palette,
    audit_legend_clarity,
    handle_tool_call,
    render_palette_preview_svg,
    suggest_marker_fallbacks,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_chart_palette",
    "audit_legend_clarity",
    "handle_tool_call",
    "render_palette_preview_svg",
    "suggest_marker_fallbacks",
]
