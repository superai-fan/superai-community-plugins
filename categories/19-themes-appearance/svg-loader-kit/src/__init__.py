"""Public exports for the svg-loader-kit plugin."""

from .svg_loader_kit import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_loader_gallery,
    generate_progress_ring,
    generate_svg_loader,
    handle_tool_call,
    list_loader_presets,
    main,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_loader_gallery",
    "generate_progress_ring",
    "generate_svg_loader",
    "handle_tool_call",
    "list_loader_presets",
    "main",
]
