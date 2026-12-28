"""Public exports for the svg-avatar-monog plugin."""

from .svg_avatar_monog import (
    PLUGIN_ID,
    TOOL_SPEC,
    extract_initials,
    generate_avatar_batch,
    generate_monogram_avatar,
    handle_tool_call,
    main,
    pick_avatar_colors,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "extract_initials",
    "generate_avatar_batch",
    "generate_monogram_avatar",
    "handle_tool_call",
    "main",
    "pick_avatar_colors",
]
