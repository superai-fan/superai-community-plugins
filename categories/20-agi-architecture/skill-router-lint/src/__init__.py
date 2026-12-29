"""SuperAI plugin package for skill-router-lint."""

from .skill_router_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_registry,
    check_intent_coverage,
    compute_tag_matrix,
    handle_tool_call,
    suggest_disambiguation,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_registry",
    "check_intent_coverage",
    "compute_tag_matrix",
    "handle_tool_call",
    "suggest_disambiguation",
]
