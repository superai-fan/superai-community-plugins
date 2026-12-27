"""Tender & Bid Document Typesetter plugin package."""

from .bid_doc_typesetter import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_cross_section_consistency,
    check_compliance_matrix,
    handle_tool_call,
    number_clauses,
    render_print_html,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_cross_section_consistency",
    "check_compliance_matrix",
    "handle_tool_call",
    "number_clauses",
    "render_print_html",
]
