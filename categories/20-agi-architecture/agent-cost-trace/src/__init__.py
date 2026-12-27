"""SuperAI plugin package for agent-cost-trace."""

from .agent_cost_trace import (
    PLUGIN_ID,
    TOOL_SPEC,
    breakdown_by_agent,
    find_critical_path,
    handle_tool_call,
    profile_spans,
    render_flame_summary,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "breakdown_by_agent",
    "find_critical_path",
    "handle_tool_call",
    "profile_spans",
    "render_flame_summary",
]
