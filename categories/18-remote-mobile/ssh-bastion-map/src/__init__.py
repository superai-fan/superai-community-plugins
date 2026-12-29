"""Public exports for the ssh-bastion-map plugin."""

from .ssh_bastion_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_bastion_graph,
    compute_jump_path,
    emit_proxyjump_config,
    handle_tool_call,
    render_bastion_mermaid,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "audit_bastion_graph",
    "compute_jump_path",
    "emit_proxyjump_config",
    "render_bastion_mermaid",
]
