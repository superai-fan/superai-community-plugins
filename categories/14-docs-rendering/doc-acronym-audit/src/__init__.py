"""Public exports for superai-doc-acronym-audit."""

from .doc_acronym_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_acronym_definitions,
    build_acronym_glossary,
    extract_acronyms,
    handle_tool_call,
    suggest_first_expansions,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_acronym_definitions",
    "build_acronym_glossary",
    "extract_acronyms",
    "handle_tool_call",
    "suggest_first_expansions",
]
