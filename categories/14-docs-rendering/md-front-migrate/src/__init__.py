"""Static-Site Frontmatter Schema Migrator plugin package."""

from .md_front_migrate import (
    PLUGIN_ID,
    TOOL_SPEC,
    batch_migrate_docs,
    handle_tool_call,
    list_schema_mappings,
    migrate_frontmatter,
    validate_target_frontmatter,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "batch_migrate_docs",
    "handle_tool_call",
    "list_schema_mappings",
    "migrate_frontmatter",
    "validate_target_frontmatter",
]
