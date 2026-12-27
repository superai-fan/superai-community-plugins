"""Cross-Boundary Local API & CORS Config Linter package exports."""

from .host_service_proxy import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cors_policy,
    audit_proxy_routes,
    handle_tool_call,
    render_proxy_manifest,
    simulate_cors_preflight,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_cors_policy",
    "audit_proxy_routes",
    "handle_tool_call",
    "render_proxy_manifest",
    "simulate_cors_preflight",
]
