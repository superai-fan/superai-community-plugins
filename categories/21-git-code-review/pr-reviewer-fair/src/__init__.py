"""pr-reviewer-fair package exports."""

from .pr_reviewer_fair import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_review_equity,
    detect_rubber_stamps,
    handle_tool_call,
    render_equity_report,
    suggest_review_rotation,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "analyze_review_equity",
    "detect_rubber_stamps",
    "suggest_review_rotation",
    "render_equity_report",
]
