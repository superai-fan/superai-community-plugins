"""SuperAI plugin package for API Over-Quota Spike & Attribution Auditor."""

from .quota_burst_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    attribute_spike_causes,
    detect_breach_episodes,
    generate_burst_audit_report,
    handle_tool_call,
    recommend_burst_caps,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "attribute_spike_causes",
    "detect_breach_episodes",
    "generate_burst_audit_report",
    "handle_tool_call",
    "recommend_burst_caps",
]
