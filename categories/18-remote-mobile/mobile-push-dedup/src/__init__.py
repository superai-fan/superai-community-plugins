"""SuperAI plugin exports for mobile-push-dedup."""

from .mobile_push_dedup import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_collapse_keys,
    compute_fanout_savings,
    handle_tool_call,
    main,
    rank_active_devices,
    simulate_push_fanout,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "simulate_push_fanout",
    "audit_collapse_keys",
    "rank_active_devices",
    "compute_fanout_savings",
    "handle_tool_call",
    "main",
]
