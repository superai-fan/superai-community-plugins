"""SuperAI plugin package for multi-turn-drift."""

from .multi_turn_drift import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_conversation,
    build_reminder_injection,
    compare_conversations,
    detect_drift_onset,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_conversation",
    "build_reminder_injection",
    "compare_conversations",
    "detect_drift_onset",
    "handle_tool_call",
]
