"""Docs Review-Date & Ownership Decay Map plugin package."""

from .doc_freshness_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_doc_freshness,
    build_refresh_schedule,
    handle_tool_call,
    render_freshness_html,
    summarize_owner_decay,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_doc_freshness",
    "build_refresh_schedule",
    "handle_tool_call",
    "render_freshness_html",
    "summarize_owner_decay",
]
