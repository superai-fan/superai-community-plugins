"""Sequential vs Parallel Agent Latency Model plugin exports."""

from .tool_latency_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_execution_modes,
    find_critical_path,
    handle_tool_call,
    recommend_parallel_batches,
    simulate_retry_tails,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "compare_execution_modes",
    "simulate_retry_tails",
    "find_critical_path",
    "recommend_parallel_batches",
]
