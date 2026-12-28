"""Public exports for superai-md-gloss-extract."""

from .md_gloss_extract import (
    PLUGIN_ID,
    TOOL_SPEC,
    diff_against_glossary,
    extract_candidate_terms,
    handle_tool_call,
    rank_terms_tfidf,
    render_glossary_stub,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "diff_against_glossary",
    "extract_candidate_terms",
    "handle_tool_call",
    "rank_terms_tfidf",
    "render_glossary_stub",
]
