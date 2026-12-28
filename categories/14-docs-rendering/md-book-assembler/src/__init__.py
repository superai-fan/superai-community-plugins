"""Multi-Chapter Markdown Book Assembler plugin package."""

from .md_book_assembler import (
    PLUGIN_ID,
    TOOL_SPEC,
    apply_glossary_links,
    assemble_book_manifest,
    check_cross_chapter_links,
    handle_tool_call,
    render_single_file_html_book,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "apply_glossary_links",
    "assemble_book_manifest",
    "check_cross_chapter_links",
    "handle_tool_call",
    "render_single_file_html_book",
]
