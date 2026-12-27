"""Structured API Error Code & Doc Generator plugin package."""

from .api_error_catalog import (
    PLUGIN_ID,
    TOOL_SPEC,
    build_problem_details,
    handle_tool_call,
    render_catalog_html,
    render_catalog_markdown,
    validate_error_catalog,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "build_problem_details",
    "handle_tool_call",
    "render_catalog_html",
    "render_catalog_markdown",
    "validate_error_catalog",
]
