"""Public exports for superai-webhook-hmac-rot."""

from .webhook_hmac_rot import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cutover_readiness,
    generate_rotation_runbook,
    handle_tool_call,
    sign_webhook_probe,
    simulate_rotation_window,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "sign_webhook_probe",
    "simulate_rotation_window",
    "audit_cutover_readiness",
    "generate_rotation_runbook",
]
