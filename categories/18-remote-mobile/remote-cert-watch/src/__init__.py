"""SuperAI plugin exports for remote-cert-watch."""

from .remote_cert_watch import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cert_inventory,
    build_renewal_calendar,
    check_san_coverage,
    handle_tool_call,
    main,
    render_expiry_report,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_cert_inventory",
    "build_renewal_calendar",
    "check_san_coverage",
    "render_expiry_report",
    "handle_tool_call",
    "main",
]
