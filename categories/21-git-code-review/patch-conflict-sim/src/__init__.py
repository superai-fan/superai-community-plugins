"""Three-Way Text & Patch Conflict Analyzer plugin exports."""

from .patch_conflict_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    plan_branch_merge_order,
    predict_patch_overlaps,
    preview_conflict_resolution,
    three_way_merge,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "plan_branch_merge_order",
    "predict_patch_overlaps",
    "preview_conflict_resolution",
    "three_way_merge",
]
