"""SuperAI plugin exports for edge-cors-matrix."""

from .edge_cors_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cors_policy,
    build_cors_matrix,
    handle_tool_call,
    main,
    render_cors_report_md,
    simulate_preflight,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_cors_policy",
    "simulate_preflight",
    "build_cors_matrix",
    "render_cors_report_md",
    "handle_tool_call",
    "main",
]
