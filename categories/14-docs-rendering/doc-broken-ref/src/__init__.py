"""Public exports for superai-doc-broken-ref."""

from .doc_broken_ref import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_doc_tree_refs,
    build_ref_graph,
    find_orphan_assets,
    handle_tool_call,
    render_broken_ref_report,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_doc_tree_refs",
    "build_ref_graph",
    "find_orphan_assets",
    "handle_tool_call",
    "render_broken_ref_report",
]
