"""Cross-OS .gitattributes & EditorConfig Builder package exports."""

from .crlf_gitattr_gen import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_editorconfig,
    audit_gitattributes,
    generate_editorconfig,
    generate_gitattributes,
    handle_tool_call,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_editorconfig",
    "audit_gitattributes",
    "generate_editorconfig",
    "generate_gitattributes",
    "handle_tool_call",
]
