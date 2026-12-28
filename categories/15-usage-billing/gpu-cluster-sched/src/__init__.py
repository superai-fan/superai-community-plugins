"""SuperAI plugin package for Inference Batch & Replica Autoscaling Modeler."""

from .gpu_cluster_sched import (
    PLUGIN_ID,
    TOOL_SPEC,
    estimate_fleet_cost,
    handle_tool_call,
    model_dynamic_batching,
    simulate_autoscale_curve,
    size_replica_count,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "estimate_fleet_cost",
    "handle_tool_call",
    "model_dynamic_batching",
    "simulate_autoscale_curve",
    "size_replica_count",
]
