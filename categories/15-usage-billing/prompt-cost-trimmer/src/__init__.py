"""SuperAI plugin package for Prompt Token & Cost Optimizer."""

from .prompt_cost_trimmer import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_prompt_bloat,
    compact_tool_schemas,
    compress_prompt,
    estimate_prompt_savings,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_prompt_bloat",
    "compact_tool_schemas",
    "compress_prompt",
    "estimate_prompt_savings",
    "handle_tool_call",
]
