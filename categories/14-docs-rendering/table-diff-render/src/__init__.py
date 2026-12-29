"""Tabular Dataset Row/Cell Diff HTML Renderer plugin package."""

from .table_diff_render import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_tables,
    handle_tool_call,
    render_table_diff_html,
    render_table_diff_markdown,
    summarize_numeric_deltas,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "diff_tables",
    "handle_tool_call",
    "render_table_diff_html",
    "render_table_diff_markdown",
    "summarize_numeric_deltas",
]
