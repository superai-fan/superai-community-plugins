"""SuperAI plugin package for Multi-Turn Chat Quadratic Token Cost Model."""

from .llm_context_cost import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_history_strategies,
    estimate_monthly_chat_budget,
    find_compaction_trigger,
    handle_tool_call,
    simulate_conversation_cost,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compare_history_strategies",
    "estimate_monthly_chat_budget",
    "find_compaction_trigger",
    "handle_tool_call",
    "simulate_conversation_cost",
]
