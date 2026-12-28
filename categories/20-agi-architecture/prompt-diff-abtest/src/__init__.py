"""SuperAI plugin package for prompt-diff-abtest."""

from .prompt_diff_abtest import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_ab_binary,
    analyze_ab_scores,
    diff_prompts,
    estimate_sample_size,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_ab_binary",
    "analyze_ab_scores",
    "diff_prompts",
    "estimate_sample_size",
    "handle_tool_call",
]
