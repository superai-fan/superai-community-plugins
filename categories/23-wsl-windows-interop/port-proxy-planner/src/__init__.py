"""WSL-Host Port Forwarding & Conflict Planner package exports."""

from .port_proxy_planner import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_free_ports,
    audit_port_mappings,
    build_declarative_plan,
    handle_tool_call,
    lint_firewall_exposure,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "allocate_free_ports",
    "audit_port_mappings",
    "build_declarative_plan",
    "handle_tool_call",
    "lint_firewall_exposure",
]
