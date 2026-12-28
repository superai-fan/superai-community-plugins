"""Follow-the-Sun On-Call Handoff Builder plugin exports."""

from .shift_handoff_log import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_handoff_packet,
    detect_expiring_silences,
    handle_tool_call,
    main,
    render_handoff_markdown,
    score_handoff_continuity,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_handoff_packet",
    "detect_expiring_silences",
    "score_handoff_continuity",
    "render_handoff_markdown",
    "handle_tool_call",
    "main",
]
