"""SuperAI plugin exports for remote-ssh-audit."""

from .remote_ssh_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_tunnel_policy,
    check_port_conflicts,
    generate_hardening_plan,
    handle_tool_call,
    lint_bastion_routes,
    main,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_tunnel_policy",
    "lint_bastion_routes",
    "check_port_conflicts",
    "generate_hardening_plan",
    "handle_tool_call",
    "main",
]
