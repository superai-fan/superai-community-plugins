"""WSL2 Memory, Swap & CPU Resource Calculator package exports."""

from .wsl_memory_tuner import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_wslconfig,
    check_oom_headroom,
    handle_tool_call,
    recommend_wslconfig,
    render_wslconfig,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_wslconfig",
    "check_oom_headroom",
    "handle_tool_call",
    "recommend_wslconfig",
    "render_wslconfig",
]
