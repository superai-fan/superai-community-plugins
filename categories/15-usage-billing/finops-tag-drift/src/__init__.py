"""SuperAI plugin package for Cloud & AI Resource Tag Compliance Auditor."""

from .finops_tag_drift import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_remediation_checklist,
    detect_tag_drift,
    evaluate_tag_policy,
    handle_tool_call,
    summarize_unallocated_risk,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_remediation_checklist",
    "detect_tag_drift",
    "evaluate_tag_policy",
    "handle_tool_call",
    "summarize_unallocated_risk",
]
