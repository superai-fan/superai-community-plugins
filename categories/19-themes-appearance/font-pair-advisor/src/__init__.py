"""Public package exports for superai-font-pair-advisor."""

from .font_pair_advisor import (
    FONT_PAIRINGS,
    PLUGIN_ID,
    SCALE_RATIOS,
    TOOL_SPEC,
    export_typography_css,
    generate_type_scale,
    handle_tool_call,
    recommend_pairing,
    score_readability,
)

__all__ = [
    "FONT_PAIRINGS",
    "PLUGIN_ID",
    "SCALE_RATIOS",
    "TOOL_SPEC",
    "export_typography_css",
    "generate_type_scale",
    "handle_tool_call",
    "recommend_pairing",
    "score_readability",
]
