"""Dependency Constraint & Lockfile Drift Auditor plugin exports."""

from .semver_compat_chk import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_lockfile_drift,
    check_version_satisfies,
    detect_constraint_conflicts,
    handle_tool_call,
    lint_dependency_specs,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_lockfile_drift",
    "check_version_satisfies",
    "detect_constraint_conflicts",
    "handle_tool_call",
    "lint_dependency_specs",
]
