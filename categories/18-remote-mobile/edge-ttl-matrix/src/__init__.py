"""SuperAI plugin exports for edge-ttl-matrix."""

from .edge_ttl_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tier_hierarchy,
    compute_propagation_bounds,
    generate_cache_headers,
    handle_tool_call,
    main,
    render_ttl_matrix_md,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_tier_hierarchy",
    "compute_propagation_bounds",
    "generate_cache_headers",
    "render_ttl_matrix_md",
    "handle_tool_call",
    "main",
]
