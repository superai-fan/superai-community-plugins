"""SuperAI plugin package for Prefix Cache TTL & Hit-Rate Cost Simulator."""

from .token_cache_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_ttl_policies,
    handle_tool_call,
    simulate_burst_pattern,
    simulate_cache_ttl,
    solve_breakeven_hits,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_ttl_policies",
    "handle_tool_call",
    "simulate_burst_pattern",
    "simulate_cache_ttl",
    "solve_breakeven_hits",
]
