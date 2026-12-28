"""MCP Tool Contract Diff & Compatibility QA plugin exports."""

from .mcp_contract_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_tool_compatibility,
    detect_possible_renames,
    diff_tool_catalogs,
    handle_tool_call,
    render_contract_report_md,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "diff_tool_catalogs",
    "check_tool_compatibility",
    "detect_possible_renames",
    "render_contract_report_md",
]
