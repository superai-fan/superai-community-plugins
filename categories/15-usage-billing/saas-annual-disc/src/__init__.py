"""Public exports for the saas-annual-disc plugin."""

from .saas_annual_disc import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_segment_discounts,
    compare_monthly_vs_annual,
    handle_tool_call,
    project_cohort_cashflow,
    sweep_annual_discounts,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_segment_discounts",
    "compare_monthly_vs_annual",
    "handle_tool_call",
    "project_cohort_cashflow",
    "sweep_annual_discounts",
]
