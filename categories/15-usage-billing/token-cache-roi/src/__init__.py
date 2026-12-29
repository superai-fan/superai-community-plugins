"""Public exports for the token-cache-roi plugin."""

from .token_cache_roi import (
    PLUGIN_ID,
    TOOL_SPEC,
    cache_sensitivity_grid,
    calculate_cache_breakeven,
    handle_tool_call,
    rank_prompt_endpoints,
    simulate_ttl_economics,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "cache_sensitivity_grid",
    "calculate_cache_breakeven",
    "handle_tool_call",
    "rank_prompt_endpoints",
    "simulate_ttl_economics",
]
