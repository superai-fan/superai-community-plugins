"""SuperAI plugin package for prompt-token-diff."""

from .prompt_token_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_edit_safety,
    diff_prompt_cache,
    estimate_invalidation_cost,
    handle_tool_call,
    suggest_tail_relocation,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_edit_safety",
    "diff_prompt_cache",
    "estimate_invalidation_cost",
    "handle_tool_call",
    "suggest_tail_relocation",
]
