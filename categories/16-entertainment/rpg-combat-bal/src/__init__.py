"""SuperAI Turn-Based Encounter DPS & TTK Balancer plugin package."""

from .rpg_combat_bal import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_unit_dpr,
    compute_ttk,
    handle_tool_call,
    simulate_encounter,
    tune_boss_hp,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_unit_dpr",
    "compute_ttk",
    "simulate_encounter",
    "tune_boss_hp",
    "handle_tool_call",
]
