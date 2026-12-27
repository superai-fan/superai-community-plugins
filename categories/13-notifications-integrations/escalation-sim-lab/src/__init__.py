"""Incident Paging Load & Burnout Simulator plugin exports."""

from .escalation_sim_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_paging_load,
    handle_tool_call,
    main,
    recommend_rotation_adjustments,
    score_burnout_risk,
    simulate_escalation_chain,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_paging_load",
    "simulate_escalation_chain",
    "score_burnout_risk",
    "recommend_rotation_adjustments",
    "handle_tool_call",
    "main",
]
