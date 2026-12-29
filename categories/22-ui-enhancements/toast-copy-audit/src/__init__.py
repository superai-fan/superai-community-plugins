"""Public exports for superai-toast-copy-audit."""

from .toast_copy_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_feedback_message,
    batch_audit_feedback,
    compute_reading_time,
    handle_tool_call,
    suggest_surface_upgrade,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_feedback_message",
    "batch_audit_feedback",
    "compute_reading_time",
    "handle_tool_call",
    "suggest_surface_upgrade",
]
