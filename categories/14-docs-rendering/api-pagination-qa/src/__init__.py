"""Public exports for superai-api-pagination-qa."""

from .api_pagination_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_list_endpoints,
    check_pagination_consistency,
    handle_tool_call,
    recommend_cursor_contract,
    render_pagination_qa_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_list_endpoints",
    "check_pagination_consistency",
    "handle_tool_call",
    "recommend_cursor_contract",
    "render_pagination_qa_markdown",
]
