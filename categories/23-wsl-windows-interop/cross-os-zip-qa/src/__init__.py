"""SuperAI plugin package for cross-os-zip-qa."""

from .cross_os_zip_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_archive_permissions,
    audit_release_archive,
    check_root_wrapping,
    handle_tool_call,
    main,
    suggest_archive_cleanup,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_archive_permissions",
    "audit_release_archive",
    "check_root_wrapping",
    "handle_tool_call",
    "main",
    "suggest_archive_cleanup",
]
