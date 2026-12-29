"""WSL Virtual-Disk & Cache Cleanup Planner package exports."""

from .wsl_disk_budget import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_cleanup_plan,
    check_disk_budget,
    classify_disk_usage,
    estimate_vhdx_compaction,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_cleanup_plan",
    "check_disk_budget",
    "classify_disk_usage",
    "estimate_vhdx_compaction",
    "handle_tool_call",
]
