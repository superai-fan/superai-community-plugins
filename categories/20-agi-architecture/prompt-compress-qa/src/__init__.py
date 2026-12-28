"""SuperAI plugin package for prompt-compress-qa."""

from .prompt_compress_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_compression,
    check_critical_invariants,
    compare_variants,
    handle_tool_call,
    suggest_safe_compress,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_compression",
    "check_critical_invariants",
    "compare_variants",
    "handle_tool_call",
    "suggest_safe_compress",
]
