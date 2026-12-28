"""Public package exports for superai-icon-svg-cleanup."""

from .icon_svg_cleanup import (
    PLUGIN_ID,
    TOOL_SPEC,
    cleanup_svg,
    cleanup_svg_batch,
    handle_tool_call,
    inspect_svg_bloat,
    round_path_data,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "cleanup_svg",
    "cleanup_svg_batch",
    "handle_tool_call",
    "inspect_svg_bloat",
    "round_path_data",
]
