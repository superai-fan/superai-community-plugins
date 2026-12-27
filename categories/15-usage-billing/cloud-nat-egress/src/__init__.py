"""Public exports for the cloud-nat-egress plugin."""

from .cloud_nat_egress import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_service_endpoints,
    calculate_nat_fleet_bill,
    compare_nat_vs_endpoint,
    find_interface_breakeven,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_service_endpoints",
    "calculate_nat_fleet_bill",
    "compare_nat_vs_endpoint",
    "find_interface_breakeven",
    "handle_tool_call",
]
