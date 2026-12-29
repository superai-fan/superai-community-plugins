"""SuperAI plugin package for Multi-Tenant Token Quota Allocator."""

from .token_quota_split import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_weighted_quotas,
    audit_quota_starvation,
    handle_tool_call,
    rebalance_pool_plan,
    simulate_burst_borrowing,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "allocate_weighted_quotas",
    "audit_quota_starvation",
    "handle_tool_call",
    "rebalance_pool_plan",
    "simulate_burst_borrowing",
]
