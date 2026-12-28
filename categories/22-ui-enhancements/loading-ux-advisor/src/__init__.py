"""Public exports for superai-loading-ux-advisor."""

from .loading_ux_advisor import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_spinner_config,
    compute_latency_percentiles,
    generate_staged_progress_copy,
    handle_tool_call,
    recommend_loading_pattern,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_spinner_config",
    "compute_latency_percentiles",
    "generate_staged_progress_copy",
    "handle_tool_call",
    "recommend_loading_pattern",
]
