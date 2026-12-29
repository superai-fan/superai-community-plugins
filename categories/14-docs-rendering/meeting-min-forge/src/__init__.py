"""Structured Meeting Minutes & Action Compiler plugin package."""

from .meeting_min_forge import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_action_items,
    build_followup_reminders,
    handle_tool_call,
    parse_meeting_notes,
    render_minutes_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_action_items",
    "build_followup_reminders",
    "handle_tool_call",
    "parse_meeting_notes",
    "render_minutes_markdown",
]
