"""Public exports for the cost-spike-rca plugin."""

from .cost_spike_rca import (
    PLUGIN_ID,
    TOOL_SPEC,
    aggregate_variance_by_dimension,
    decompose_spend_variance,
    handle_tool_call,
    rank_root_cause_drivers,
    render_waterfall_svg,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "aggregate_variance_by_dimension",
    "decompose_spend_variance",
    "handle_tool_call",
    "rank_root_cause_drivers",
    "render_waterfall_svg",
]
