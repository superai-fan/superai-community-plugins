"""Public exports for superai-form-flow-metrics."""

from .form_flow_metrics import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_form_variants,
    handle_tool_call,
    optimize_form_grouping,
    score_form_friction,
    suggest_input_upgrades,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_form_variants",
    "handle_tool_call",
    "optimize_form_grouping",
    "score_form_friction",
    "suggest_input_upgrades",
]
