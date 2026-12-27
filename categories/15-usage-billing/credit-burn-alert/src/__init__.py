"""SuperAI plugin package for Prepaid Grant & Commitment Burn Projector."""

from .credit_burn_alert import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_grant_portfolio,
    calculate_optimal_burn_pace,
    generate_burn_alerts,
    handle_tool_call,
    project_credit_runway,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_grant_portfolio",
    "calculate_optimal_burn_pace",
    "generate_burn_alerts",
    "handle_tool_call",
    "project_credit_runway",
]
