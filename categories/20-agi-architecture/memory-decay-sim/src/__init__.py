"""SuperAI plugin package for memory-decay-sim."""

from .memory_decay_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    consolidate_memories,
    handle_tool_call,
    prune_to_budget,
    retrieve_memories,
    simulate_decay,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "consolidate_memories",
    "handle_tool_call",
    "prune_to_budget",
    "retrieve_memories",
    "simulate_decay",
]
