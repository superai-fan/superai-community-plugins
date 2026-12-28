"""pr-doc-sync-gate package exports."""

from .pr_doc_sync_gate import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_doc_freshness,
    check_doc_sync,
    handle_tool_call,
    render_doc_sync_report,
    resolve_required_docs,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "check_doc_sync",
    "resolve_required_docs",
    "audit_doc_freshness",
    "render_doc_sync_report",
]
