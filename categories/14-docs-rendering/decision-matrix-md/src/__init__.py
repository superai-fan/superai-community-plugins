"""Weighted Trade-off & RFC Decision Matrix plugin package."""

from .decision_matrix_md import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    render_decision_html,
    render_decision_markdown,
    run_sensitivity_check,
    score_decision_matrix,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "render_decision_html",
    "render_decision_markdown",
    "run_sensitivity_check",
    "score_decision_matrix",
]
