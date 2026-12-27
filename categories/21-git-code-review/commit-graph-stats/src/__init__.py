"""Git History Bus-Factor & Churn Analyzer plugin exports."""

from .commit_graph_stats import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_code_churn,
    build_onboarding_risk_report,
    compute_bus_factor,
    detect_temporal_coupling,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_code_churn",
    "build_onboarding_risk_report",
    "compute_bus_factor",
    "detect_temporal_coupling",
    "handle_tool_call",
]
