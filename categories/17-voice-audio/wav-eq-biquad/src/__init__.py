"""Pure-Python RBJ Biquad Peaking/Shelf Audio EQ plugin."""

from .wav_eq_biquad import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_wav_band_energy,
    apply_biquad_eq_wav,
    compute_eq_response,
    handle_tool_call,
    list_eq_presets,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_wav_band_energy",
    "apply_biquad_eq_wav",
    "compute_eq_response",
    "handle_tool_call",
    "list_eq_presets",
]
