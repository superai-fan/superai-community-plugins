"""Docs Frontmatter & Metadata Schema Linter plugin package."""

from .yaml_front_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_docs_metadata,
    build_metadata_index,
    handle_tool_call,
    parse_yaml_frontmatter,
    validate_frontmatter_schema,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_docs_metadata",
    "build_metadata_index",
    "handle_tool_call",
    "parse_yaml_frontmatter",
    "validate_frontmatter_schema",
]
