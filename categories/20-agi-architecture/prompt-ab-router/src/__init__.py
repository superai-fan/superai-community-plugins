"""SuperAI plugin package for prompt-ab-router."""

from .prompt_ab_router import (
    PLUGIN_ID,
    TOOL_SPEC,
    assign_variant,
    audit_bucket_split,
    handle_tool_call,
    simulate_bandit,
    ucb1_select,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "assign_variant",
    "audit_bucket_split",
    "handle_tool_call",
    "simulate_bandit",
    "ucb1_select",
]
