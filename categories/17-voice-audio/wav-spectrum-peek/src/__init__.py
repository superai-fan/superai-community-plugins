"""SuperAI plugin exports for wav-spectrum-peek."""

from .wav_spectrum_peek import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_wav_spectrum,
    compare_wav_spectra,
    estimate_wav_pitch,
    handle_tool_call,
    render_ascii_spectrum,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_wav_spectrum",
    "compare_wav_spectra",
    "estimate_wav_pitch",
    "handle_tool_call",
    "render_ascii_spectrum",
]
