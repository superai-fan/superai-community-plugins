"""SuperAI plugin package for repo-relpath-qa."""

from .repo_relpath_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_repo_refs,
    find_orphan_files,
    handle_tool_call,
    main,
    resolve_relative_ref,
    suggest_ref_fixes,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_repo_refs",
    "find_orphan_files",
    "handle_tool_call",
    "main",
    "resolve_relative_ref",
    "suggest_ref_fixes",
]
