"""SuperAI plugin exports for mobile-app-links."""

from .mobile_app_links import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_route_parity,
    find_route_conflicts,
    handle_tool_call,
    main,
    render_route_matrix_md,
    resolve_deep_link,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_route_parity",
    "resolve_deep_link",
    "find_route_conflicts",
    "render_route_matrix_md",
    "handle_tool_call",
    "main",
]
