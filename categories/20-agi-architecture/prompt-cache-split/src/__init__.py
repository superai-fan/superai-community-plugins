"""SuperAI plugin package for prompt-cache-split."""

from .prompt_cache_split import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_cache_breakers,
    estimate_cache_savings,
    handle_tool_call,
    measure_common_prefix,
    optimize_layout,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "detect_cache_breakers",
    "estimate_cache_savings",
    "handle_tool_call",
    "measure_common_prefix",
    "optimize_layout",
]
