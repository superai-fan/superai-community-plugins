"""SuperAI plugin package for win-wsl-port-map."""

from .win_wsl_port_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    allocate_project_ports,
    audit_port_allocations,
    export_service_config,
    handle_tool_call,
    main,
    plan_distro_port_blocks,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "allocate_project_ports",
    "audit_port_allocations",
    "export_service_config",
    "handle_tool_call",
    "main",
    "plan_distro_port_blocks",
]
