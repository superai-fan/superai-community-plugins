"""Open-Source README Structure & Quality QA plugin package."""

from .readme_badge_audit import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_readme,
    audit_readme_links,
    generate_readme_skeleton,
    handle_tool_call,
    render_audit_report_markdown,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_readme",
    "audit_readme_links",
    "generate_readme_skeleton",
    "handle_tool_call",
    "render_audit_report_markdown",
]
