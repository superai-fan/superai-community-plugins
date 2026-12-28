"""SuperAI LLM VRAM & Quantization Estimator plugin package."""

from .model_quant_est import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
