"""Public exports for superai-spec-glossary-xref."""

from .spec_glossary_xref import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_glossary_aliases,
    build_term_index,
    find_unlinked_mentions,
    handle_tool_call,
    inject_glossary_links,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_glossary_aliases",
    "build_term_index",
    "find_unlinked_mentions",
    "handle_tool_call",
    "inject_glossary_links",
]
