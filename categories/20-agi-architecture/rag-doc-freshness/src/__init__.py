"""SuperAI plugin package for rag-doc-freshness."""

from .rag_doc_freshness import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_freshness,
    build_refresh_queue,
    handle_tool_call,
    scan_deprecated_refs,
    summarize_kb_health,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_freshness",
    "build_refresh_queue",
    "handle_tool_call",
    "scan_deprecated_refs",
    "summarize_kb_health",
]
