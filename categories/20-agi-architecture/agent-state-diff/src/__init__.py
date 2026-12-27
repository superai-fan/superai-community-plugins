"""SuperAI plugin package for agent-state-diff."""

from .agent_state_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_invariants,
    diff_states,
    find_divergence,
    handle_tool_call,
    rewind_and_patch,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_invariants",
    "diff_states",
    "find_divergence",
    "handle_tool_call",
    "rewind_and_patch",
]
