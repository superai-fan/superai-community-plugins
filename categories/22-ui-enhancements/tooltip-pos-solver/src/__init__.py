"""Public exports for superai-tooltip-pos-solver."""

from .tooltip_pos_solver import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_tooltip_collisions,
    evaluate_all_placements,
    handle_tool_call,
    render_placement_svg,
    solve_popover_position,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_tooltip_collisions",
    "evaluate_all_placements",
    "handle_tool_call",
    "render_placement_svg",
    "solve_popover_position",
]
