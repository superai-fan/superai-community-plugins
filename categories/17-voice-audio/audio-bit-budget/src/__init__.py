"""Pure-Python Audio File-Size, Bitrate & Hosting Budget plugin."""

from .audio_bit_budget import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_codec_profiles,
    estimate_audio_size,
    estimate_hosting_budget,
    handle_tool_call,
    solve_max_duration,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_codec_profiles",
    "estimate_audio_size",
    "estimate_hosting_budget",
    "handle_tool_call",
    "solve_max_duration",
]
