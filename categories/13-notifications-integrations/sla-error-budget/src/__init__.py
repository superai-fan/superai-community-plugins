"""SLO Error-Budget Burn-Rate Alert Modeler plugin exports."""

from .sla_error_budget import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_burn_rate_matrix,
    compute_error_budget,
    evaluate_burn_alerts,
    handle_tool_call,
    main,
    project_budget_exhaustion,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_error_budget",
    "build_burn_rate_matrix",
    "evaluate_burn_alerts",
    "project_budget_exhaustion",
    "handle_tool_call",
    "main",
]
