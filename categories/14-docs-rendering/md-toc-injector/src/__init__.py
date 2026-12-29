"""GFM Table-of-Contents Generator & Checker plugin package."""

from .md_toc_injector import (
    PLUGIN_ID,
    TOOL_SPEC,
    check_toc_drift,
    extract_headings,
    generate_toc,
    handle_tool_call,
    inject_toc,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "check_toc_drift",
    "extract_headings",
    "generate_toc",
    "handle_tool_call",
    "inject_toc",
]
