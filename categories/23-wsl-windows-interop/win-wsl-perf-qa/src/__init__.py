"""Cross-OS Build & Watcher Bottleneck Audit package exports."""

from .win_wsl_perf_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_build_manifest,
    check_inotify_budget,
    estimate_migration_speedup,
    handle_tool_call,
    recommend_watcher_ignores,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_build_manifest",
    "check_inotify_budget",
    "estimate_migration_speedup",
    "handle_tool_call",
    "recommend_watcher_ignores",
]
