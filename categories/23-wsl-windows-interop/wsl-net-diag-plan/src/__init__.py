"""WSL2 DNS, Proxy & MTU Config Diagnostics package exports."""

from .wsl_net_diag_plan import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_proxy_config,
    audit_resolv_conf,
    handle_tool_call,
    recommend_mtu,
    render_network_templates,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_proxy_config",
    "audit_resolv_conf",
    "handle_tool_call",
    "recommend_mtu",
    "render_network_templates",
]
