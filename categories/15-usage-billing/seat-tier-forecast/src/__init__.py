"""SuperAI plugin package for Headcount Growth & SaaS Spend Forecaster."""

from .seat_tier_forecast import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_variance_bands,
    compare_prepay_vs_monthly,
    detect_tier_cliffs,
    forecast_seat_spend,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_variance_bands",
    "compare_prepay_vs_monthly",
    "detect_tier_cliffs",
    "forecast_seat_spend",
    "handle_tool_call",
]
