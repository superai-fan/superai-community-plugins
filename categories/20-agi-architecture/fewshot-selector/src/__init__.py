"""SuperAI plugin package for fewshot-selector."""

from .fewshot_selector import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_example_pool,
    format_fewshot_block,
    handle_tool_call,
    prune_near_duplicates,
    select_mmr,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_example_pool",
    "format_fewshot_block",
    "handle_tool_call",
    "prune_near_duplicates",
    "select_mmr",
]
