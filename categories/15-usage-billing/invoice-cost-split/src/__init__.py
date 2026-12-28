"""SuperAI plugin package for invoice-cost-split."""

from .invoice_cost_split import PLUGIN_ID, TOOL_SPEC, handle_tool, main

__all__ = ["PLUGIN_ID", "TOOL_SPEC", "handle_tool", "main"]
