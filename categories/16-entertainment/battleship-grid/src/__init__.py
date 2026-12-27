"""SuperAI Battleship Fleet Placement & Heat-Map Lab plugin package."""

from .battleship_grid import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_heatmap,
    handle_tool_call,
    render_heatmap_svg,
    resolve_shots,
    validate_fleet,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "validate_fleet",
    "resolve_shots",
    "compute_heatmap",
    "render_heatmap_svg",
    "handle_tool_call",
]
