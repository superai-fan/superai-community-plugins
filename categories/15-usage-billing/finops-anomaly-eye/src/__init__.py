"""SuperAI plugin package for AI FinOps Spend Anomaly Detector."""

from .finops_anomaly_eye import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_spend_anomalies,
    diagnose_cost_drivers,
    forecast_month_end_burn,
    generate_finops_report,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "detect_spend_anomalies",
    "diagnose_cost_drivers",
    "forecast_month_end_burn",
    "generate_finops_report",
    "handle_tool_call",
]
