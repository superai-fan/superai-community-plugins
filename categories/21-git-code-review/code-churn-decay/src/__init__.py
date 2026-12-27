"""code-churn-decay package exports."""

from .code_churn_decay import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_module_churn,
    compute_survival_curve,
    handle_tool_call,
    identify_refactor_hotspots,
    render_stability_report,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "compute_module_churn",
    "identify_refactor_hotspots",
    "compute_survival_curve",
    "render_stability_report",
]
