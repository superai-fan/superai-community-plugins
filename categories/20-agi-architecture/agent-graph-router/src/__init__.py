"""SuperAI plugin package for agent-graph-router."""

from .agent_graph_router import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_graph_metrics,
    handle_tool_call,
    render_mermaid,
    simulate_graph,
    validate_graph,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_graph_metrics",
    "handle_tool_call",
    "render_mermaid",
    "simulate_graph",
    "validate_graph",
]
