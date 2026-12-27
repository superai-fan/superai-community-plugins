"""Contract Clause Map & Diff Checklist plugin package."""

from .contract_clause_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_clause_checklist,
    extract_obligations_deadlines,
    handle_tool_call,
    parse_clause_tree,
    render_clause_diff_html,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_clause_checklist",
    "extract_obligations_deadlines",
    "handle_tool_call",
    "parse_clause_tree",
    "render_clause_diff_html",
]
