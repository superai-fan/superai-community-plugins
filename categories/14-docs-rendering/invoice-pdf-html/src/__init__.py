"""Print-Ready Invoice & Quote HTML Engine plugin package."""

from .invoice_pdf_html import (
    PLUGIN_ID,
    TOOL_SPEC,
    calculate_invoice_totals,
    format_invoice_summary,
    handle_tool_call,
    render_invoice_html,
    verify_invoice_arithmetic,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "calculate_invoice_totals",
    "format_invoice_summary",
    "handle_tool_call",
    "render_invoice_html",
    "verify_invoice_arithmetic",
]
