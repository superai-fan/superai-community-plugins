"""Public exports for superai-md-diff-changelog."""

from .md_diff_changelog import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_code_blocks,
    diff_doc_sections,
    diff_markdown_tables,
    generate_migration_notes,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "diff_code_blocks",
    "diff_doc_sections",
    "diff_markdown_tables",
    "generate_migration_notes",
    "handle_tool_call",
]
