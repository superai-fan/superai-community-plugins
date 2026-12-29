"""Public exports for superai-svg-venn-matrix."""

from .svg_venn_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_venn_regions,
    handle_tool_call,
    render_feature_matrix_html,
    render_feature_matrix_svg,
    render_venn_svg,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_venn_regions",
    "handle_tool_call",
    "render_feature_matrix_html",
    "render_feature_matrix_svg",
    "render_venn_svg",
]
