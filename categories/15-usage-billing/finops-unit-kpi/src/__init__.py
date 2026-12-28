"""SuperAI plugin package for Cloud Cost-Per-Order & Unit Metric Engine."""

from .finops_unit_kpi import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_cost_elasticity,
    compute_unit_cost_series,
    detect_unit_cost_anomalies,
    generate_unit_kpi_brief,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "calculate_cost_elasticity",
    "compute_unit_cost_series",
    "detect_unit_cost_anomalies",
    "generate_unit_kpi_brief",
    "handle_tool_call",
]
