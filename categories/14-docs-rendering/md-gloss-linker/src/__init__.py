"""Public exports for superai-md-gloss-linker."""

from .md_gloss_linker import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_abbreviations,
    extract_abbreviations,
    handle_tool_call,
    inject_abbreviation_defs,
    render_abbr_html,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_abbreviations",
    "extract_abbreviations",
    "handle_tool_call",
    "inject_abbreviation_defs",
    "render_abbr_html",
]
