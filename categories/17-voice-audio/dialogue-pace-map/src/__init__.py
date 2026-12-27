"""SuperAI plugin exports for dialogue-pace-map."""

from .dialogue_pace_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_turn_taking,
    build_transition_matrix,
    detect_monologue_spikes,
    handle_tool_call,
    render_timeline_svg,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_turn_taking",
    "build_transition_matrix",
    "detect_monologue_spikes",
    "handle_tool_call",
    "render_timeline_svg",
]
