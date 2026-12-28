"""Public exports for the offline-conflict plugin."""

from .offline_conflict import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    merge_g_counter,
    merge_or_set,
    three_way_json_merge,
    verify_crdt_convergence,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "three_way_json_merge",
    "merge_g_counter",
    "merge_or_set",
    "verify_crdt_convergence",
]
