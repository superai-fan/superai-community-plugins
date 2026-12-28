"""git-branch-clean package exports."""

from .git_branch_clean import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_pruning_plan,
    classify_branches,
    handle_tool_call,
    render_cleanup_report,
    summarize_branch_owners,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "classify_branches",
    "build_pruning_plan",
    "summarize_branch_owners",
    "render_cleanup_report",
]
