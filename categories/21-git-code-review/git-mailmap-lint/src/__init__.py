"""Contributors, Authors & Mailmap Hygiene QA plugin exports."""

from .git_mailmap_lint import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_existing_mailmap,
    detect_duplicate_identities,
    generate_mailmap_rules,
    handle_tool_call,
    render_authors_md,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_existing_mailmap",
    "detect_duplicate_identities",
    "generate_mailmap_rules",
    "handle_tool_call",
    "render_authors_md",
]
