"""Transitive Dependency Tree & Diamond QA plugin exports."""

from .semver_dep_tree import (
    PLUGIN_ID,
    TOOL_SPEC,
    detect_diamond_conflicts,
    handle_tool_call,
    render_dep_tree_report,
    resolve_dep_tree,
    suggest_upgrade_paths,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "detect_diamond_conflicts",
    "handle_tool_call",
    "render_dep_tree_report",
    "resolve_dep_tree",
    "suggest_upgrade_paths",
]
