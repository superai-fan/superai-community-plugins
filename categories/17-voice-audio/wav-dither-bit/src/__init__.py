"""SuperAI plugin exports for wav-dither-bit."""

from .wav_dither_bit import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_wav_bit_stats,
    compare_dither_modes,
    convert_wav_bit_depth,
    handle_tool_call,
    measure_quantization_snr,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_wav_bit_stats",
    "compare_dither_modes",
    "convert_wav_bit_depth",
    "handle_tool_call",
    "measure_quantization_snr",
]
