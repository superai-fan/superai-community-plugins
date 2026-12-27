"""SuperAI plugin package for agent-memory-dedup."""

from .agent_memory_dedup import (
    PLUGIN_ID,
    TOOL_SPEC,
    compute_simhash,
    detect_conflicts,
    find_duplicates,
    handle_tool_call,
    merge_memories,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "compute_simhash",
    "detect_conflicts",
    "find_duplicates",
    "handle_tool_call",
    "merge_memories",
]
