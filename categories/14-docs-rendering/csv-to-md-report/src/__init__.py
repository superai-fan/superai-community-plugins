"""CSV/JSON Dataset to Executive Markdown Report plugin package."""

from .csv_to_md_report import (
    PLUGIN_ID,
    TOOL_SPEC,
    handle_tool_call,
    profile_dataset,
    rank_top_n,
    render_executive_html,
    render_executive_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "profile_dataset",
    "rank_top_n",
    "render_executive_html",
    "render_executive_markdown",
]
