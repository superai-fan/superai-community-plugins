"""SuperAI plugin package for multi-agent-sla."""

from .multi_agent_sla import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_turn_budget,
    estimate_rework_impact,
    handle_tool_call,
    recommend_worker_count,
    simulate_swarm,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_turn_budget",
    "estimate_rework_impact",
    "handle_tool_call",
    "recommend_worker_count",
    "simulate_swarm",
]
