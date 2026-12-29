"""SuperAI plugin exports for wav-dsp-lab."""

from .wav_dsp_lab import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_wav,
    apply_fade,
    apply_fir,
    design_fir_kernel,
    downmix_mono,
    handle_tool_call,
    normalize_gain,
    process_wav,
    read_wav_pcm,
    remove_dc_offset,
    synthesize_tone,
    write_wav_pcm,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_wav",
    "apply_fade",
    "apply_fir",
    "design_fir_kernel",
    "downmix_mono",
    "handle_tool_call",
    "normalize_gain",
    "process_wav",
    "read_wav_pcm",
    "remove_dc_offset",
    "synthesize_tone",
    "write_wav_pcm",
]
