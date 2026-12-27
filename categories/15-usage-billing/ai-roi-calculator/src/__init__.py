"""SuperAI plugin package for AI Feature Productivity & Payback Modeler."""

from .ai_roi_calculator import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_ai_initiatives,
    compute_ai_roi,
    handle_tool_call,
    run_roi_sensitivity,
    solve_breakeven_adoption,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_ai_initiatives",
    "compute_ai_roi",
    "handle_tool_call",
    "run_roi_sensitivity",
    "solve_breakeven_adoption",
]
