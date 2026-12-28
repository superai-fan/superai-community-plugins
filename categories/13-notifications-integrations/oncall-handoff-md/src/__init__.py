"""Public exports for superai-oncall-handoff-md."""

from .oncall_handoff_md import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_carryover_checklist,
    compute_shift_metrics,
    handle_tool_call,
    render_engineer_handoff_md,
    render_executive_digest_md,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "compute_shift_metrics",
    "build_carryover_checklist",
    "render_engineer_handoff_md",
    "render_executive_digest_md",
]
