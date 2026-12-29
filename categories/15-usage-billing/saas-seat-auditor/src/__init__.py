"""SuperAI plugin package for SaaS Seat Utilization & Renewal Auditor."""

from .saas_seat_auditor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_seat_utilization,
    detect_overlapping_tools,
    handle_tool_call,
    model_renewal_savings,
    recommend_tier_downgrades,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_seat_utilization",
    "detect_overlapping_tools",
    "handle_tool_call",
    "model_renewal_savings",
    "recommend_tier_downgrades",
]
