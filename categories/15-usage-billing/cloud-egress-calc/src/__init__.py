"""SuperAI plugin package for Cloud Storage & Egress Cost Modeler."""

from .cloud_egress_calc import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_tiered_egress,
    estimate_storage_bill,
    forecast_growth_curve,
    handle_tool_call,
    optimize_lifecycle_policy,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "calculate_tiered_egress",
    "estimate_storage_bill",
    "forecast_growth_curve",
    "handle_tool_call",
    "optimize_lifecycle_policy",
]
