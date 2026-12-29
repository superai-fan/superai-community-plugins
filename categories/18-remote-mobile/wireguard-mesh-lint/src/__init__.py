"""Public exports for the wireguard-mesh-lint plugin."""

from .wireguard_mesh_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_mesh_topology,
    detect_cidr_overlaps,
    handle_tool_call,
    lint_peer_configs,
    render_mermaid_topology,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "audit_mesh_topology",
    "detect_cidr_overlaps",
    "lint_peer_configs",
    "render_mermaid_topology",
]
