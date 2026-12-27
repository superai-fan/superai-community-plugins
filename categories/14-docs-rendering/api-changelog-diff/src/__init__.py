"""REST Endpoint & Response Diff Doc Builder plugin package."""

from .api_changelog_diff import (
    PLUGIN_ID,
    TOOL_SPEC,
    classify_semver_bump,
    diff_api_catalogs,
    handle_tool_call,
    render_migration_guide_html,
    render_migration_guide_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "classify_semver_bump",
    "diff_api_catalogs",
    "handle_tool_call",
    "render_migration_guide_html",
    "render_migration_guide_markdown",
]
