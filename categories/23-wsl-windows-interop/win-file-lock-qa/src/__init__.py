"""Cross-OS Build Artifact & Lock-Contention package exports."""

from .win_file_lock_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_build_races,
    detect_lock_contention,
    handle_tool_call,
    plan_safe_waves,
    summarize_artifact_owners,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_build_races",
    "detect_lock_contention",
    "handle_tool_call",
    "plan_safe_waves",
    "summarize_artifact_owners",
]
