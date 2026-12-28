"""Safe Multi-Commit Revert & Rollback Planner plugin exports."""

from .git_revert_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_revert_hazards,
    build_rollback_checklist,
    detect_downstream_conflicts,
    handle_tool_call,
    plan_revert_sequence,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_revert_hazards",
    "build_rollback_checklist",
    "detect_downstream_conflicts",
    "handle_tool_call",
    "plan_revert_sequence",
]
