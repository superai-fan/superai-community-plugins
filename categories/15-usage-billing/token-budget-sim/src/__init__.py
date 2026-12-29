"""SuperAI plugin package for Multi-User Monthly Token Pool Simulator."""

from .token_budget_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_pooled_vs_per_user,
    evaluate_rollover_policy,
    handle_tool_call,
    simulate_token_pool,
    size_pool_for_confidence,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_pooled_vs_per_user",
    "evaluate_rollover_policy",
    "handle_tool_call",
    "simulate_token_pool",
    "size_pool_for_confidence",
]
