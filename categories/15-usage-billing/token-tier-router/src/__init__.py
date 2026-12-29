"""SuperAI plugin package for Budget-Aware Model Tier Routing Planner."""

from .token_tier_router import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_pareto_frontier,
    generate_routing_policy,
    handle_tool_call,
    route_request_batch,
    score_task_complexity,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_pareto_frontier",
    "generate_routing_policy",
    "handle_tool_call",
    "route_request_batch",
    "score_task_complexity",
]
