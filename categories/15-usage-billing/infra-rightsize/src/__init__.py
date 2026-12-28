"""SuperAI plugin package for Compute CPU/RAM Utilization Right-Sizer."""

from .infra_rightsize import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_fleet_rightsizing,
    handle_tool_call,
    rank_savings_opportunities,
    recommend_instance_sku,
    summarize_utilization_stats,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_fleet_rightsizing",
    "handle_tool_call",
    "rank_savings_opportunities",
    "recommend_instance_sku",
    "summarize_utilization_stats",
]
