"""Public exports for superai-md-code-tabs-gen."""

from .md_code_tabs_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_code_tab_parity,
    convert_mkdocs_to_docusaurus,
    handle_tool_call,
    parse_mkdocs_tabs,
    render_code_tabs,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_code_tab_parity",
    "convert_mkdocs_to_docusaurus",
    "handle_tool_call",
    "parse_mkdocs_tabs",
    "render_code_tabs",
]
