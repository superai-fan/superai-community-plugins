"""Git Submodule & Pinning Hygiene Auditor plugin exports."""

from .git_submodule_qa import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_submodule_hygiene,
    handle_tool_call,
    parse_gitmodules,
    render_submodule_report,
    verify_commit_pins,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_submodule_hygiene",
    "handle_tool_call",
    "parse_gitmodules",
    "render_submodule_report",
    "verify_commit_pins",
]
