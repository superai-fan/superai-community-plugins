"""Public exports for the api-version-sunset plugin."""

from .api_version_sunset import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_compatibility_matrix,
    build_sunset_notice_plan,
    calculate_sunset_blast_radius,
    evaluate_client_version,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "evaluate_client_version",
    "calculate_sunset_blast_radius",
    "audit_compatibility_matrix",
    "build_sunset_notice_plan",
]
