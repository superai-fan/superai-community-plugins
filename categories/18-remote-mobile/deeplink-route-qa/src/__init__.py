"""Public exports for the deeplink-route-qa plugin."""

from .deeplink_route_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_aasa_config,
    audit_assetlinks,
    audit_route_table,
    handle_tool_call,
    match_deeplink_url,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "audit_aasa_config",
    "audit_assetlinks",
    "audit_route_table",
    "match_deeplink_url",
]
