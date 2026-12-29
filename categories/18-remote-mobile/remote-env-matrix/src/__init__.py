"""Public exports for the remote-env-matrix plugin."""

from .remote_env_matrix import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_port_exposure,
    build_env_matrix,
    build_remediation_plan,
    detect_fleet_drift,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "detect_fleet_drift",
    "build_env_matrix",
    "build_remediation_plan",
    "audit_port_exposure",
]
