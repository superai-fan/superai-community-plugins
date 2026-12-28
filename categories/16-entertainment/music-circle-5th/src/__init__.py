"""SuperAI Circle of Fifths, Modulation & Key Lab plugin package."""

from .music_circle_5th import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_key_distance,
    find_modulation_path,
    handle_tool_call,
    inspect_key,
    render_circle_svg,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "inspect_key",
    "compute_key_distance",
    "find_modulation_path",
    "render_circle_svg",
    "handle_tool_call",
]
