"""SuperAI plugin package for Sync vs Batch LLM Pricing Simulator."""

from .batch_pricing_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_sla_tradeoff_matrix,
    compare_pricing_modes,
    handle_tool_call,
    simulate_hourly_offpeak,
    solve_breakeven_split,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_sla_tradeoff_matrix",
    "compare_pricing_modes",
    "handle_tool_call",
    "simulate_hourly_offpeak",
    "solve_breakeven_split",
]
