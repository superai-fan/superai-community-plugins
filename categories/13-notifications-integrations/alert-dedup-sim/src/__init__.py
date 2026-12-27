"""Public exports for superai-alert-dedup-sim."""

from .alert_dedup_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_dedup_policies,
    detect_alert_storms,
    handle_tool_call,
    render_dedup_report_md,
    simulate_dedup_policy,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "simulate_dedup_policy",
    "compare_dedup_policies",
    "detect_alert_storms",
    "render_dedup_report_md",
]
