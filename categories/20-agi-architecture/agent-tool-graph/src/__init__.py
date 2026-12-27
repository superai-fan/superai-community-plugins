"""SuperAI plugin package for agent-tool-graph."""

from .agent_tool_graph import (
    PLUGIN_ID,
    TOOL_SPEC,
    find_adapter_gaps,
    find_tool_chain,
    handle_tool_call,
    match_compatible_edges,
    render_dataflow_mermaid,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "find_adapter_gaps",
    "find_tool_chain",
    "handle_tool_call",
    "match_compatible_edges",
    "render_dataflow_mermaid",
]
