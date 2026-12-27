"""SuperAI plugin exports for edge-rate-limiter."""

from .edge_rate_limiter import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_sync_strategies,
    compute_overshoot_bounds,
    handle_tool_call,
    main,
    plan_quota_allocation,
    simulate_multi_pop_limiter,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "simulate_multi_pop_limiter",
    "compare_sync_strategies",
    "compute_overshoot_bounds",
    "plan_quota_allocation",
    "handle_tool_call",
    "main",
]
