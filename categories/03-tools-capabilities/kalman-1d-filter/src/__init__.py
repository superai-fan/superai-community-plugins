"""SuperAI 1D Kalman & Signal Smoothing Kit plugin package."""

from .kalman_1d_filter import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
