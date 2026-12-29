"""Pure-Python WAV Auto-Split by Silence plugin."""

from .wav_trim_silence import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_silence_intervals,
    detect_speech_segments,
    export_trimmed_segments,
    handle_tool_call,
    suggest_silence_threshold,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "detect_silence_intervals",
    "detect_speech_segments",
    "export_trimmed_segments",
    "handle_tool_call",
    "suggest_silence_threshold",
]
