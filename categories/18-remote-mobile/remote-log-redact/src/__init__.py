"""SuperAI plugin exports for remote-log-redact."""

from .remote_log_redact import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_bundle_entries,
    build_redaction_policy,
    handle_tool_call,
    main,
    redact_log_text,
    verify_redaction_clean,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "redact_log_text",
    "audit_bundle_entries",
    "verify_redaction_clean",
    "build_redaction_policy",
    "handle_tool_call",
    "main",
]
