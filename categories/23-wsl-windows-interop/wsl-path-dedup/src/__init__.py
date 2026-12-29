"""Cross-OS Duplicate File & Hash Triage Kit package exports."""

from .wsl_path_dedup import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_retention_plan,
    find_duplicate_groups,
    handle_tool_call,
    identify_hardlink_candidates,
    summarize_bloat_by_dir,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_retention_plan",
    "find_duplicate_groups",
    "handle_tool_call",
    "identify_hardlink_candidates",
    "summarize_bloat_by_dir",
]
