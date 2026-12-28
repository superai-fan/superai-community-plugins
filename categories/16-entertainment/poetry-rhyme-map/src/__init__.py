"""SuperAI End-Rhyme Scheme & Stanza Pattern Analyzer plugin package."""

from .poetry_rhyme_map import (
    PLUGIN_ID,
    TOOL_SPEC,
    analyze_rhyme_scheme,
    audit_stanza_structure,
    compare_rhyme_pair,
    count_syllables_and_meter,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "analyze_rhyme_scheme",
    "count_syllables_and_meter",
    "compare_rhyme_pair",
    "audit_stanza_structure",
    "handle_tool_call",
]
