"""Public exports for superai-doc-toc-depth-qa."""

from .doc_toc_depth_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_doc_balance,
    detect_wall_of_text,
    handle_tool_call,
    render_balance_svg,
    render_structure_report,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_doc_balance",
    "detect_wall_of_text",
    "handle_tool_call",
    "render_balance_svg",
    "render_structure_report",
]
