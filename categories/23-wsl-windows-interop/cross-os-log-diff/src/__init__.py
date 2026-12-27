"""SuperAI plugin package for cross-os-log-diff."""

from .cross_os_log_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_cross_os_logs,
    extract_log_errors,
    handle_tool_call,
    main,
    normalize_build_log,
    summarize_log_noise,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "diff_cross_os_logs",
    "extract_log_errors",
    "handle_tool_call",
    "main",
    "normalize_build_log",
    "summarize_log_noise",
]
