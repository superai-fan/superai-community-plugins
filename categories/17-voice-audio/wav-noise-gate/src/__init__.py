"""SuperAI plugin exports for wav-noise-gate."""

from .wav_noise_gate import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_compressor,
    apply_noise_gate,
    handle_tool_call,
    measure_dynamics_profile,
    process_voice_dynamics,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "apply_compressor",
    "apply_noise_gate",
    "handle_tool_call",
    "measure_dynamics_profile",
    "process_voice_dynamics",
]
