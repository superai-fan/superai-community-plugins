"""SuperAI plugin package for LLM GPU VRAM & Quantization Estimator."""

from .gpu_vram_estimator import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_quantization_matrix,
    estimate_max_context_length,
    estimate_vram_footprint,
    handle_tool_call,
    recommend_gpu_topology,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_quantization_matrix",
    "estimate_max_context_length",
    "estimate_vram_footprint",
    "handle_tool_call",
    "recommend_gpu_topology",
]
