"""Public exports for superai-kpi-card-composer."""

from .kpi_card_composer import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_sparkline_svg,
    compute_kpi_stats,
    handle_tool_call,
    render_kpi_card,
    render_kpi_dashboard,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_sparkline_svg",
    "compute_kpi_stats",
    "handle_tool_call",
    "render_kpi_card",
    "render_kpi_dashboard",
]
