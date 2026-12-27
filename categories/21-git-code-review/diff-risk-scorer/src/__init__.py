"""Change-Risk & Blast-Radius PR Scorer plugin exports."""

from .diff_risk_scorer import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_scatter_entropy,
    handle_tool_call,
    recommend_mitigations,
    render_risk_badge_report,
    score_change_risk,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_scatter_entropy",
    "handle_tool_call",
    "recommend_mitigations",
    "render_risk_badge_report",
    "score_change_risk",
]
