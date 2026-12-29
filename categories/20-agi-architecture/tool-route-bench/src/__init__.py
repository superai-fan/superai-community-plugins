"""SuperAI plugin package for tool-route-bench."""

from .tool_route_bench import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_routers,
    detect_tool_overlap,
    handle_tool_call,
    route_query,
    score_router,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_routers",
    "detect_tool_overlap",
    "handle_tool_call",
    "route_query",
    "score_router",
]
