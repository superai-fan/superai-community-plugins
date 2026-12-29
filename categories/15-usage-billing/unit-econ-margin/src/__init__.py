"""SuperAI plugin package for AI SaaS Unit Economics & Margin Modeler."""

from .unit_econ_margin import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_task_cogs,
    evaluate_plan_margins,
    handle_tool_call,
    run_margin_sensitivity,
    solve_breakeven_pricing,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "calculate_task_cogs",
    "evaluate_plan_margins",
    "handle_tool_call",
    "run_margin_sensitivity",
    "solve_breakeven_pricing",
]
