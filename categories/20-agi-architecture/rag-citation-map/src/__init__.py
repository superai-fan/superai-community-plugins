"""Sentence-to-Source Alignment Matrix Lab plugin exports."""

from .rag_citation_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    align_answer_to_sources,
    check_citation_tags,
    find_ungrounded_sentences,
    handle_tool_call,
    render_alignment_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "handle_tool_call",
    "align_answer_to_sources",
    "find_ungrounded_sentences",
    "check_citation_tags",
    "render_alignment_markdown",
]
