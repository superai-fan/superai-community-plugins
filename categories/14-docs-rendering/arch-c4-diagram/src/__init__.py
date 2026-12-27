"""C4 Architecture Model to Mermaid & SVG plugin package."""

from .arch_c4_diagram import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    render_c4_mermaid,
    render_c4_svg,
    summarize_c4_inventory,
    validate_c4_model,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "render_c4_mermaid",
    "render_c4_svg",
    "summarize_c4_inventory",
    "validate_c4_model",
]
