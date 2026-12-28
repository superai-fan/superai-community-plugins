"""Bilingual Glossary & Terminology Auditor plugin package."""

from .glossary_term_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_terminology,
    build_glossary_index,
    check_acronym_expansion,
    handle_tool_call,
    suggest_preferred_replacements,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_terminology",
    "build_glossary_index",
    "check_acronym_expansion",
    "handle_tool_call",
    "suggest_preferred_replacements",
]
