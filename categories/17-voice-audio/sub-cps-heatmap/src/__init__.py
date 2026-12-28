"""Pure-Python Subtitle Reading-Speed Heatmap & QA plugin."""

from .sub_cps_heatmap import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_subtitle_cps,
    compare_cps_presets,
    find_fast_cues,
    handle_tool_call,
    render_cps_heatmap_svg,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_subtitle_cps",
    "compare_cps_presets",
    "find_fast_cues",
    "handle_tool_call",
    "render_cps_heatmap_svg",
]
