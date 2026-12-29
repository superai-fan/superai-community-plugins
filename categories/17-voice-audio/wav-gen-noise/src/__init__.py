"""Pure-Python White/Pink/Brown Noise WAV synthesizer plugin."""

from .wav_gen_noise import (
    PLUGIN_ID,
    TOOL_SPEC,
    generate_noise_wav,
    handle_tool_call,
    list_noise_presets,
    measure_noise_tilt,
    mix_noise_layers_wav,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "generate_noise_wav",
    "handle_tool_call",
    "list_noise_presets",
    "measure_noise_tilt",
    "mix_noise_layers_wav",
]
