"""Pure-Python WAV Crossfade & Multi-Join plugin."""

from .wav_fade_splice import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_clip_compatibility,
    generate_crossfade_curve,
    handle_tool_call,
    plan_splice_timeline,
    splice_wav_clips,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_clip_compatibility",
    "generate_crossfade_curve",
    "handle_tool_call",
    "plan_splice_timeline",
    "splice_wav_clips",
]
