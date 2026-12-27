"""Public exports for the cloud-egress-map plugin."""

from .cloud_egress_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    aggregate_by_service_pair,
    analyze_traffic_matrix,
    handle_tool_call,
    recommend_colocation_moves,
    simulate_compression_savings,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "aggregate_by_service_pair",
    "analyze_traffic_matrix",
    "handle_tool_call",
    "recommend_colocation_moves",
    "simulate_compression_savings",
]
