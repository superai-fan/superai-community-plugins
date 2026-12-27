"""Host vs WSL Environment Variable Diff Tool package exports."""

from .env_diff_bridge import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_required_keys,
    detect_case_collisions,
    diff_env_snapshots,
    handle_tool_call,
    render_diff_report,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_required_keys",
    "detect_case_collisions",
    "diff_env_snapshots",
    "handle_tool_call",
    "render_diff_report",
]
