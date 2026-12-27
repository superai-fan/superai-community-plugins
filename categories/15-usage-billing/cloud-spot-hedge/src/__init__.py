"""SuperAI plugin package for Spot vs On-Demand Fallback Cost Modeler."""

from .cloud_spot_hedge import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_checkpoint_intervals,
    handle_tool_call,
    model_effective_spot_cost,
    optimize_hedge_mix,
    solve_breakeven_preemption,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_checkpoint_intervals",
    "handle_tool_call",
    "model_effective_spot_cost",
    "optimize_hedge_mix",
    "solve_breakeven_preemption",
]
