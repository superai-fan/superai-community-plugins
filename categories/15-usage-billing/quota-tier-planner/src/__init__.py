"""SuperAI plugin package for API Quota & Capacity Tier Planner."""

from .quota_tier_planner import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_capacity_plan,
    estimate_batch_savings,
    handle_tool_call,
    optimize_tier_mix,
    simulate_quota_queue,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_capacity_plan",
    "estimate_batch_savings",
    "handle_tool_call",
    "optimize_tier_mix",
    "simulate_quota_queue",
]
