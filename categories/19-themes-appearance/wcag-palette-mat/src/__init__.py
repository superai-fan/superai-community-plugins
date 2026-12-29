"""Public package exports for superai-wcag-palette-mat."""

from .wcag_palette_mat import (
    DEFAULT_PALETTE,
    PLUGIN_ID,
    TOOL_SPEC,
    apca_lc,
    build_contrast_matrix,
    compute_pair_contrast,
    handle_tool_call,
    render_matrix_markdown,
    render_swatch_html,
    wcag_ratio,
)

__all__ = [
    "DEFAULT_PALETTE",
    "PLUGIN_ID",
    "TOOL_SPEC",
    "apca_lc",
    "build_contrast_matrix",
    "compute_pair_contrast",
    "handle_tool_call",
    "render_matrix_markdown",
    "render_swatch_html",
    "wcag_ratio",
]
