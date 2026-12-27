"""Cross-OS .gitignore & Glob Pattern Auditor package exports."""

from .cross_path_glob import (
    PLUGIN_ID,
    TOOL_SPEC,
    audit_gitignore,
    detect_shadowed_rules,
    handle_tool_call,
    normalize_gitignore,
    simulate_glob_match,
)

__all__ = [
    "PLUGIN_ID",
    "TOOL_SPEC",
    "audit_gitignore",
    "detect_shadowed_rules",
    "handle_tool_call",
    "normalize_gitignore",
    "simulate_glob_match",
]
