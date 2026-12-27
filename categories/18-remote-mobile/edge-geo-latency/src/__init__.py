"""Public exports for the edge-geo-latency plugin."""

from .edge_geo_latency import (
    PLUGIN_ID,
    TOOL_SPEC,
    estimate_pair_rtt,
    evaluate_pop_coverage,
    handle_tool_call,
    list_reference_pops,
    optimize_pop_placement,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "estimate_pair_rtt",
    "evaluate_pop_coverage",
    "optimize_pop_placement",
    "list_reference_pops",
]
