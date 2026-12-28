"""SuperAI plugin package for win-wsl-line-len."""

from .win_wsl_line_len import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_repo_path_lengths,
    compute_checkout_budget,
    handle_tool_call,
    main,
    rank_longest_paths,
    suggest_path_shortening,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_repo_path_lengths",
    "compute_checkout_budget",
    "handle_tool_call",
    "main",
    "rank_longest_paths",
    "suggest_path_shortening",
]
