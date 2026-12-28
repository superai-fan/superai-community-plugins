"""User Notification Preference & Channel Matrix plugin exports."""

from .notif_pref_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_preference_matrix,
    build_unsubscribe_receipt,
    handle_tool_call,
    main,
    resolve_delivery_channels,
    summarize_channel_reach,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "resolve_delivery_channels",
    "audit_preference_matrix",
    "build_unsubscribe_receipt",
    "summarize_channel_reach",
    "handle_tool_call",
    "main",
]
