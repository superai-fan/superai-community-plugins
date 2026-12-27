"""Public exports for the deep-link-builder plugin."""

from .deep_link_builder import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_campaign_url,
    build_utm_link,
    detect_campaign_collisions,
    handle_tool_call,
    strip_tracking_params,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "build_utm_link",
    "audit_campaign_url",
    "detect_campaign_collisions",
    "strip_tracking_params",
]
