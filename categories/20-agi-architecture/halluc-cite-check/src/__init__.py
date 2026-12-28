"""SuperAI plugin package for halluc-cite-check."""

from .halluc_cite_check import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_numeric_claims,
    build_bibliography,
    handle_tool_call,
    suggest_citations,
    verify_citations,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_numeric_claims",
    "build_bibliography",
    "handle_tool_call",
    "suggest_citations",
    "verify_citations",
]
