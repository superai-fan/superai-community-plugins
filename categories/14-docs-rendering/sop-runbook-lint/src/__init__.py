"""Runbook & SOP Completeness Auditor plugin package."""

from .sop_runbook_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_runbook,
    check_runbook_anchors,
    extract_sop_checklist,
    handle_tool_call,
    render_readiness_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_runbook",
    "check_runbook_anchors",
    "extract_sop_checklist",
    "handle_tool_call",
    "render_readiness_markdown",
]
