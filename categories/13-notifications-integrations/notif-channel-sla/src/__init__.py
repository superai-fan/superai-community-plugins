"""Public exports for superai-notif-channel-sla."""

from .notif_channel_sla import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_failover_loops,
    evaluate_fallback_chain,
    handle_tool_call,
    recommend_channel_order,
    render_fallback_map_md,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "evaluate_fallback_chain",
    "detect_failover_loops",
    "recommend_channel_order",
    "render_fallback_map_md",
]
