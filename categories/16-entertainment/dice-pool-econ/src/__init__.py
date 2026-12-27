"""Public package exports for dice-pool-econ."""

from .dice_pool_econ import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_dice_pool,
    compute_combo_odds,
    handle_tool_call,
    hypergeometric_draw,
    simulate_mulligan,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_dice_pool",
    "compute_combo_odds",
    "handle_tool_call",
    "hypergeometric_draw",
    "simulate_mulligan",
]
