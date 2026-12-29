"""Multi-Document RAG Prompt Budget Slicer plugin exports."""

from .prompt_token_pack import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_proportional_budget,
    allocate_waterfill_budget,
    audit_budget_utilization,
    handle_tool_call,
    pack_rag_prompt,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "allocate_waterfill_budget",
    "allocate_proportional_budget",
    "pack_rag_prompt",
    "audit_budget_utilization",
]
