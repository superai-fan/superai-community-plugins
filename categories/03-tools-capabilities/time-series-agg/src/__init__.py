"""SuperAI Time-Series Resampler & Anomaly Kit plugin package."""

from .time_series_agg import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
