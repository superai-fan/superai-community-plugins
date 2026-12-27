"""SuperAI plugin package for agent-budget-sched."""

from .agent_budget_sched import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_budgets,
    analyze_critical_path,
    handle_tool_call,
    plan_early_stop,
    simulate_preemption,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "allocate_budgets",
    "analyze_critical_path",
    "handle_tool_call",
    "plan_early_stop",
    "simulate_preemption",
]
