"""SuperAI plugin package for SaaS MRR, NRR & Cohort Retention Modeler."""

from .sub_churn_cohort import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_cohort_retention,
    calculate_ltv_cac_table,
    compute_mrr_waterfall,
    forecast_mrr_runrate,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_cohort_retention",
    "calculate_ltv_cac_table",
    "compute_mrr_waterfall",
    "forecast_mrr_runrate",
    "handle_tool_call",
]
