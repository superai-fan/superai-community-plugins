"""Case-Insensitive Collision & Git Path QA package exports."""

from .win_path_case_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_repo_paths,
    check_checkout_limits,
    find_case_collisions,
    handle_tool_call,
    suggest_git_renames,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_repo_paths",
    "check_checkout_limits",
    "find_case_collisions",
    "handle_tool_call",
    "suggest_git_renames",
]
