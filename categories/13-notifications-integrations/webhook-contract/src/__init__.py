"""Event-Driven Webhook Schema Version Gate plugin exports."""

from .webhook_contract import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_deprecation_notice,
    check_compatibility_gate,
    diff_event_schemas,
    handle_tool_call,
    main,
    validate_event_envelope,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "diff_event_schemas",
    "check_compatibility_gate",
    "validate_event_envelope",
    "build_deprecation_notice",
    "handle_tool_call",
    "main",
]
