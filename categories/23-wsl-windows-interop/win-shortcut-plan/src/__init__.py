"""Cross-OS Launcher & Alias Config Planner package exports."""

from .win_shortcut_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_launchers,
    build_windows_metadata,
    handle_tool_call,
    render_desktop_entries,
    render_posix_aliases,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_launchers",
    "build_windows_metadata",
    "handle_tool_call",
    "render_desktop_entries",
    "render_posix_aliases",
]
