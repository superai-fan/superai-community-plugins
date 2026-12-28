"""Markdown Code-Fence Syntax & Info Auditor plugin package."""

from .md_codeblock_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_code_blocks,
    extract_code_blocks,
    handle_tool_call,
    render_codeblock_report_markdown,
    summarize_code_languages,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_code_blocks",
    "extract_code_blocks",
    "handle_tool_call",
    "render_codeblock_report_markdown",
    "summarize_code_languages",
]
