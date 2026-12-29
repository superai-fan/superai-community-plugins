"""Event Fan-Out & Backpressure Simulator plugin exports."""

from .webhook_fanout_sim import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_slow_consumers,
    estimate_tail_amplification,
    handle_tool_call,
    main,
    model_circuit_shedding,
    simulate_fanout_queues,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "simulate_fanout_queues",
    "detect_slow_consumers",
    "model_circuit_shedding",
    "estimate_tail_amplification",
    "handle_tool_call",
    "main",
]
