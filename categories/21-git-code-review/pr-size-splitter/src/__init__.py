"""Oversized PR Slicer & Stack Planner plugin exports."""

from .pr_size_splitter import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    parse_unified_diff,
    plan_stacked_prs,
    render_stack_markdown,
    score_pr_risk,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "parse_unified_diff",
    "plan_stacked_prs",
    "render_stack_markdown",
    "score_pr_risk",
]
