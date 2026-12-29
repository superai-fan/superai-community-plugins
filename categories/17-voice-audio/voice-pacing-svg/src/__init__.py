"""Pure-Python Speech Cadence & Pause Heatmap SVG Lab plugin."""

from .voice_pacing_svg import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_speech_cadence,
    find_pacing_outliers,
    handle_tool_call,
    render_pacing_heatmap_svg,
    summarize_cadence_profile,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_speech_cadence",
    "find_pacing_outliers",
    "handle_tool_call",
    "render_pacing_heatmap_svg",
    "summarize_cadence_profile",
]
