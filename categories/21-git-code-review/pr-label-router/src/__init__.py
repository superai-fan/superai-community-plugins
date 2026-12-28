"""Diff-Path to PR Auto-Label & Triage Router plugin exports."""

from .pr_label_router import (
    PLUGIN_ID,
    TOOL_SPEC,
    assign_size_label,
    audit_label_rules,
    build_triage_plan,
    evaluate_pr_labels,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "assign_size_label",
    "audit_label_rules",
    "build_triage_plan",
    "evaluate_pr_labels",
    "handle_tool_call",
]
