"""SuperAI plugin package for dag-parallel-plan."""

from .dag_parallel_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_resource_conflicts,
    estimate_speedup,
    handle_tool_call,
    plan_parallel_waves,
    render_waves_mermaid,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "detect_resource_conflicts",
    "estimate_speedup",
    "handle_tool_call",
    "plan_parallel_waves",
    "render_waves_mermaid",
]
