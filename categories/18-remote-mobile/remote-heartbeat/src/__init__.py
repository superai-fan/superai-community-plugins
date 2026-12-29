"""SuperAI plugin exports for remote-heartbeat."""

from .remote_heartbeat import (
    PLUGIN_ID,
    TOOL_SPEC,
    compare_heartbeat_detectors,
    compute_phi_score,
    handle_tool_call,
    main,
    simulate_failure_detector,
    tune_heartbeat_lease,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "simulate_failure_detector",
    "compare_heartbeat_detectors",
    "compute_phi_score",
    "tune_heartbeat_lease",
    "handle_tool_call",
    "main",
]
